-- An acknowledgement never edits an uncertain request or invents an observed charge.
ALTER TABLE character_runs ADD CONSTRAINT character_run_request_pin UNIQUE(tenant_id,id,input_hash);
ALTER TABLE character_jobs ADD CONSTRAINT character_job_run_pin UNIQUE(tenant_id,id,character_run_id);
CREATE TABLE character_reconciliations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 character_run_id uuid NOT NULL, influencer_id uuid NOT NULL, job_id uuid NOT NULL,
 input_hash text NOT NULL CHECK(input_hash ~ '^[0-9a-f]{64}$'),
 spend_policy_id uuid NOT NULL, maximum_combined_cost_usd numeric NOT NULL CHECK(maximum_combined_cost_usd>0 AND maximum_combined_cost_usd<=1000),
 expires_at timestamptz NOT NULL, accepted_unknown_charge boolean NOT NULL CHECK(accepted_unknown_charge),
 reason text NOT NULL CHECK(length(btrim(reason)) BETWEEN 20 AND 2000 AND reason=btrim(reason) AND reason !~ '[[:cntrl:]]'),
 request jsonb NOT NULL, input_request_hash text NOT NULL CHECK(input_request_hash=private.visual_hash(request)),
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 actor_id uuid NOT NULL, correlation_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,id,character_run_id,influencer_id),
 UNIQUE(tenant_id,character_run_id), UNIQUE(tenant_id,idempotency_key),
 FOREIGN KEY(tenant_id,character_run_id,influencer_id) REFERENCES character_runs(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,character_run_id,input_hash) REFERENCES character_runs(tenant_id,id,input_hash),
 FOREIGN KEY(tenant_id,job_id,character_run_id) REFERENCES character_jobs(tenant_id,id,character_run_id),
 FOREIGN KEY(tenant_id,spend_policy_id) REFERENCES media_spend_policies(tenant_id,id),
 FOREIGN KEY(tenant_id,actor_id) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK(expires_at>created_at AND expires_at<=created_at+interval '24 hours')
);
CREATE TABLE character_replacements (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 reconciliation_id uuid NOT NULL, original_run_id uuid NOT NULL, influencer_id uuid NOT NULL,
 replacement_run_id uuid NOT NULL, actor_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,reconciliation_id), UNIQUE(tenant_id,replacement_run_id),
 FOREIGN KEY(tenant_id,reconciliation_id,original_run_id,influencer_id) REFERENCES character_reconciliations(tenant_id,id,character_run_id,influencer_id),
 FOREIGN KEY(tenant_id,replacement_run_id,influencer_id) REFERENCES character_runs(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,actor_id) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK(original_run_id<>replacement_run_id)
);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['character_reconciliations','character_replacements'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant())',t);
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,mediaos_runtime',t);
  EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
  EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_record()',t);
 END LOOP;
END $$;

CREATE FUNCTION public.reconcile_character_run(runid uuid, p jsonb, correlation uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; j public.character_jobs; b public.media_spend_policies;
 q public.character_reconciliations; amount numeric; expires timestamptz; request_input jsonb; rid uuid;
BEGIN
 IF NOT public.billing_platform_operator() OR NOT public.has_role('APPROVER') THEN
  RAISE EXCEPTION 'Platform owner and approver permission required' USING ERRCODE='42501'; END IF;
 IF NOT private.media_keys(p,ARRAY['schema_version','job_id','input_hash','character_config_version_id','visual_config_version_id','spend_policy_id','maximum_combined_cost_usd','expires_at','accepted_unknown_charge','reason','idempotency_key'])
 OR p->'schema_version' IS DISTINCT FROM '1'::jsonb OR p->'accepted_unknown_charge' IS DISTINCT FROM 'true'::jsonb
 OR jsonb_typeof(p->'reason') IS DISTINCT FROM 'string' OR length(btrim(p->>'reason')) NOT BETWEEN 20 AND 2000
 OR p->>'reason'<>btrim(p->>'reason') OR p->>'reason' ~ '[[:cntrl:]]'
 OR jsonb_typeof(p->'idempotency_key') IS DISTINCT FROM 'string' OR length(p->>'idempotency_key') NOT BETWEEN 1 AND 128
 OR coalesce(p->>'input_hash','') !~ '^[0-9a-f]{64}$' OR correlation IS NULL THEN
  RAISE EXCEPTION 'Exact bounded reconciliation acknowledgement required' USING ERRCODE='23514'; END IF;
 amount:=private.media_decimal(p,'maximum_combined_cost_usd',1000);
 expires:=private.media_utc(p,'expires_at');
 request_input:=jsonb_build_object('character_run_id',runid,'payload',p);
 PERFORM pg_advisory_xact_lock(hashtextextended('character-reconcile:'||public.context_tenant()::text||':'||(p->>'idempotency_key'),0));
 SELECT * INTO q FROM public.character_reconciliations WHERE tenant_id=public.context_tenant() AND idempotency_key=p->>'idempotency_key';
 IF q.id IS NOT NULL THEN
  IF q.input_request_hash IS DISTINCT FROM private.visual_hash(request_input) THEN RAISE EXCEPTION 'Character reconciliation idempotency conflict' USING ERRCODE='23505'; END IF;
  RETURN q.id;
 END IF;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 IF r.id IS NULL THEN RAISE EXCEPTION 'Character run not found' USING ERRCODE='P0002'; END IF;
 IF r.status<>'UNKNOWN_OUTCOME' THEN RAISE EXCEPTION 'An uncertain terminal attempt is required' USING ERRCODE='23514'; END IF;
 PERFORM private.character_current(r);
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 SELECT * INTO j FROM public.character_jobs WHERE tenant_id=r.tenant_id AND character_run_id=r.id FOR UPDATE;
 IF r.mode<>'GENERATE' OR r.status<>'UNKNOWN_OUTCOME' OR r.manifest IS NOT NULL
 OR j.id IS NULL OR j.status<>'UNKNOWN_OUTCOME' OR j.result IS NOT NULL OR j.actual_cost IS NOT NULL
 OR j.expected_max_cost<=0 OR j.id IS DISTINCT FROM (p->>'job_id')::uuid OR r.input_hash IS DISTINCT FROM p->>'input_hash'
 OR r.character_config_version_id IS DISTINCT FROM (p->>'character_config_version_id')::uuid
 OR r.visual_config_version_id IS DISTINCT FROM (p->>'visual_config_version_id')::uuid
 OR EXISTS(SELECT 1 FROM public.character_reconciliations WHERE tenant_id=r.tenant_id AND character_run_id=r.id) THEN
  RAISE EXCEPTION 'Unresolved exact uncertain attempt with no saved portrait required' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id AND id<>r.id
  AND status IN ('GENERATING','UNKNOWN_OUTCOME')) THEN RAISE EXCEPTION 'Other uncertain identity work requires separate review' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||r.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF b.id IS NULL OR b.id IS DISTINCT FROM (p->>'spend_policy_id')::uuid OR NOT b.enabled OR b.expires_at<=clock_timestamp()
 OR expires<=clock_timestamp() OR expires>clock_timestamp()+interval '24 hours' OR expires>b.expires_at
 OR amount<=j.expected_max_cost OR amount>j.expected_max_cost+b.per_day_usd THEN
  RAISE EXCEPTION 'Current bounded reconciliation spending policy required' USING ERRCODE='23514'; END IF;
 INSERT INTO public.character_reconciliations(tenant_id,character_run_id,influencer_id,job_id,input_hash,spend_policy_id,
  maximum_combined_cost_usd,expires_at,accepted_unknown_charge,reason,request,input_request_hash,idempotency_key,actor_id,correlation_id)
 VALUES(r.tenant_id,r.id,r.influencer_id,j.id,r.input_hash,b.id,amount,expires,true,p->>'reason',request_input,
  private.visual_hash(request_input),p->>'idempotency_key',public.context_principal(),correlation) RETURNING id INTO rid;
 PERFORM private.character_event(r,'CHARACTER_UNKNOWN_RECONCILED',jsonb_build_object('reconciliation_id',rid,'job_id',j.id,
  'resolution','ACKNOWLEDGED_NO_VALID_ARTIFACT','reservation_retained',true,'actual_charge_known',false,
  'authorization_mode',CASE WHEN session_user='mediaos_admin' THEN 'ADMIN_MAINTENANCE' ELSE 'AUTHENTICATED_OWNER' END));
 RETURN rid;
END $$;

CREATE FUNCTION public.start_character_replacement(runid uuid, reconciliation uuid, offer uuid, request_key text, correlation uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE old public.character_runs; q public.character_reconciliations; link public.character_replacements;
 p public.character_generation_policies; b public.media_spend_policies; existing public.character_runs;
 previous public.character_jobs; request_input jsonb; rid uuid; maxcost numeric;
BEGIN
 IF NOT public.billing_platform_operator() OR NOT public.has_role('APPROVER') THEN
  RAISE EXCEPTION 'Platform owner and approver permission required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL OR reconciliation IS NULL OR offer IS NULL THEN
  RAISE EXCEPTION 'Exact reconciliation and offer consent required' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('character-create:'||public.context_tenant()::text||':'||request_key,0));
 SELECT * INTO q FROM public.character_reconciliations WHERE tenant_id=public.context_tenant() AND id=reconciliation AND character_run_id=runid;
 IF q.id IS NULL THEN RAISE EXCEPTION 'Character reconciliation not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO old FROM public.character_runs WHERE tenant_id=q.tenant_id AND id=q.character_run_id;
 PERFORM 1 FROM public.influencers WHERE tenant_id=q.tenant_id AND id=q.influencer_id FOR UPDATE;
 SELECT * INTO q FROM public.character_reconciliations WHERE tenant_id=q.tenant_id AND id=q.id FOR UPDATE;
 SELECT * INTO link FROM public.character_replacements WHERE tenant_id=q.tenant_id AND reconciliation_id=q.id;
 IF link.id IS NOT NULL THEN
  SELECT * INTO existing FROM public.character_runs WHERE tenant_id=q.tenant_id AND id=link.replacement_run_id;
  IF existing.idempotency_key IS DISTINCT FROM request_key OR existing.policy_id IS DISTINCT FROM offer THEN
   RAISE EXCEPTION 'This reconciliation already has its one replacement' USING ERRCODE='23505'; END IF;
  RETURN existing.id;
 END IF;
 IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=q.tenant_id AND idempotency_key=request_key) THEN
  RAISE EXCEPTION 'Character replacement idempotency conflict' USING ERRCODE='23505'; END IF;
 PERFORM private.character_current(old);
 IF old.status<>'UNKNOWN_OUTCOME' OR old.manifest IS NOT NULL OR old.input_hash<>q.input_hash THEN
  RAISE EXCEPTION 'Exact reconciled uncertain request required' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=q.tenant_id AND influencer_id=q.influencer_id AND id<>old.id
  AND status IN ('GENERATING','UNKNOWN_OUTCOME')) THEN RAISE EXCEPTION 'Other uncertain identity work requires separate review' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('character-policy:'||q.tenant_id::text,0));
 SELECT * INTO p FROM public.character_generation_policies WHERE tenant_id=q.tenant_id ORDER BY version DESC LIMIT 1;
 IF p.id IS NULL OR p.id IS DISTINCT FROM offer OR p.payload->'enabled' IS DISTINCT FROM 'true'::jsonb
 OR private.media_utc(p.payload,'price_checked_at')>clock_timestamp()
 OR private.media_utc(p.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age() THEN
  RAISE EXCEPTION 'Current reviewed exact appearance offer required' USING ERRCODE='23514'; END IF;
 maxcost:=(p.payload->>'image_usd_per_image')::numeric;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||q.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=q.tenant_id ORDER BY version DESC LIMIT 1;
 SELECT * INTO previous FROM public.character_jobs WHERE tenant_id=q.tenant_id AND id=q.job_id;
 IF b.id IS DISTINCT FROM q.spend_policy_id OR NOT b.enabled OR b.expires_at<=clock_timestamp()
 OR q.expires_at<=clock_timestamp() OR previous.expected_max_cost+maxcost>q.maximum_combined_cost_usd THEN
  RAISE EXCEPTION 'Retained original reservation and replacement exceed authorized policy' USING ERRCODE='23514'; END IF;
 request_input:=jsonb_build_object('schema_version',1,'influencer_id',old.influencer_id,'character_config_version_id',old.character_config_version_id,
  'visual_config_version_id',old.visual_config_version_id,'mode','GENERATE','direction',old.direction,'maximum_cost_usd',maxcost,'image_manifest',NULL,
  'reconciliation_id',q.id,'original_run_id',old.id);
 INSERT INTO public.character_runs(tenant_id,influencer_id,character_config_version_id,visual_config_version_id,policy_id,mode,direction,
  maximum_cost_usd,idempotency_key,input_hash,request,status,created_by,correlation_id)
 VALUES(old.tenant_id,old.influencer_id,old.character_config_version_id,old.visual_config_version_id,p.id,'GENERATE',old.direction,
  maxcost,request_key,private.visual_hash(request_input),request_input,'CREATED',public.context_principal(),correlation) RETURNING id INTO rid;
 INSERT INTO public.character_replacements(tenant_id,reconciliation_id,original_run_id,influencer_id,replacement_run_id,actor_id)
 VALUES(q.tenant_id,q.id,old.id,old.influencer_id,rid,public.context_principal());
 SELECT * INTO existing FROM public.character_runs WHERE tenant_id=q.tenant_id AND id=rid;
 PERFORM private.character_event(existing,'CHARACTER_REPLACEMENT_CREATED',jsonb_build_object('original_run_id',old.id,'reconciliation_id',q.id,
  'input_hash',existing.input_hash,'human_approval_required',true));
 RETURN rid;
END $$;

-- Only the exact separately linked replacement can pass the old uncertainty.
CREATE OR REPLACE FUNCTION public.reserve_character_job(runid uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; p public.character_generation_policies; b public.media_spend_policies; input_data jsonb; jid uuid; character jsonb;
 q public.character_reconciliations; previous public.character_jobs;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 PERFORM private.character_current(r);
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 IF r.mode<>'GENERATE' OR r.status<>'CREATED' OR EXISTS(SELECT 1 FROM public.character_jobs WHERE tenant_id=r.tenant_id AND character_run_id=r.id) THEN
  RAISE EXCEPTION 'A character generation attempt cannot be blindly replayed' USING ERRCODE='23514'; END IF;
 SELECT c.* INTO q FROM public.character_replacements l JOIN public.character_reconciliations c ON c.tenant_id=l.tenant_id AND c.id=l.reconciliation_id
 WHERE l.tenant_id=r.tenant_id AND l.replacement_run_id=r.id;
 IF EXISTS(SELECT 1 FROM public.character_runs other WHERE other.tenant_id=r.tenant_id AND other.influencer_id=r.influencer_id AND other.id<>r.id
  AND (other.status='GENERATING' OR (other.status='UNKNOWN_OUTCOME' AND other.id IS DISTINCT FROM q.character_run_id))) THEN
  RAISE EXCEPTION 'Resolve another running or uncertain identity attempt before paid work' USING ERRCODE='23514'; END IF;
 SELECT * INTO p FROM public.character_generation_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF p.id IS DISTINCT FROM r.policy_id OR p.payload->'enabled'<>'true'::jsonb
 OR private.media_utc(p.payload,'price_checked_at')>clock_timestamp() OR private.media_utc(p.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age()
 OR (p.payload->>'image_usd_per_image')::numeric>r.maximum_cost_usd THEN
  RAISE EXCEPTION 'Exact current reviewed policy and explicit budget required' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||r.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF b.id IS NULL OR NOT b.enabled OR b.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Enabled unexpired media spend policy required' USING ERRCODE='23514'; END IF;
 IF q.id IS NOT NULL THEN
  SELECT * INTO previous FROM public.character_jobs WHERE tenant_id=q.tenant_id AND id=q.job_id;
  IF q.spend_policy_id IS DISTINCT FROM b.id OR q.expires_at<=clock_timestamp() OR previous.status<>'UNKNOWN_OUTCOME'
  OR previous.expected_max_cost+(p.payload->>'image_usd_per_image')::numeric>q.maximum_combined_cost_usd THEN
   RAISE EXCEPTION 'Exact reconciliation combined ceiling expired or exhausted' USING ERRCODE='23514'; END IF;
 END IF;
 SELECT payload INTO character FROM public.character_config_versions WHERE tenant_id=r.tenant_id AND id=r.character_config_version_id AND influencer_id=r.influencer_id;
 input_data:=jsonb_build_object('schema_version',1,'model','gemini-3.1-flash-image','character',character,'direction',r.direction,
  'policy_hash',p.content_hash,'request_hash',r.input_hash,'character_config_version_id',r.character_config_version_id,'visual_config_version_id',r.visual_config_version_id);
 INSERT INTO public.character_jobs(tenant_id,character_run_id,influencer_id,attempt,provider,model,input,input_hash,status,expected_max_cost,spend_policy_id)
 VALUES(r.tenant_id,r.id,r.influencer_id,1,'gemini','gemini-3.1-flash-image',input_data,private.visual_hash(input_data),'RUNNING',(p.payload->>'image_usd_per_image')::numeric,b.id) RETURNING id INTO jid;
 UPDATE public.character_runs SET status='GENERATING',updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 PERFORM private.character_event(r,'CHARACTER_GENERATION_RESERVED',jsonb_build_object('job_id',jid,'provider','gemini','maximum_cost',p.payload->>'image_usd_per_image'));
 RETURN jid;
END $$;
REVOKE ALL ON FUNCTION public.reconcile_character_run(uuid,jsonb,uuid),public.start_character_replacement(uuid,uuid,uuid,text,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reconcile_character_run(uuid,jsonb,uuid),public.start_character_replacement(uuid,uuid,uuid,text,uuid) TO mediaos_runtime;

-- Explicit migration/admin maintenance authority is separate from browser authentication.
-- It attributes this bounded operation to the verified requester without reusing a
-- read-only token, inventing a credential, granting roles or impersonating a session.
CREATE FUNCTION private.authorize_character_maintenance(tenant uuid, requester uuid, runid uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF session_user<>'mediaos_admin' THEN RAISE EXCEPTION 'Separate maintenance database role required' USING ERRCODE='42501'; END IF;
 IF tenant IS NULL OR requester IS NULL OR runid IS NULL OR NOT EXISTS(
  SELECT 1 FROM public.principals p JOIN public.tenant_memberships m ON m.principal_id=p.id
  JOIN private.billing_tenants t ON t.tenant_id=m.tenant_id JOIN private.billing_accounts a ON a.id=t.account_id
  WHERE m.tenant_id=tenant AND p.id=requester AND p.active AND 'ADMIN'=ANY(m.roles)
   AND a.owner_exempt AND a.owner_principal_id=p.id)
 OR NOT EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=tenant AND id=runid) THEN
  RAISE EXCEPTION 'Active platform owner and exact owned maintenance target required' USING ERRCODE='42501'; END IF;
 INSERT INTO private.request_context VALUES(pg_backend_pid(),txid_current(),tenant,requester)
 ON CONFLICT(pid) DO UPDATE SET tx=excluded.tx,tenant_id=excluded.tenant_id,principal_id=excluded.principal_id;
END $$;
REVOKE ALL ON FUNCTION private.authorize_character_maintenance(uuid,uuid,uuid) FROM PUBLIC,mediaos_runtime;
