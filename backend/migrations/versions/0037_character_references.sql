-- Character setup is a separate operational subject, never fabricated story evidence.
CREATE TABLE character_generation_policies (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 version int NOT NULL CHECK(version>0), schema_version int NOT NULL CHECK(schema_version=1),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 content_hash text NOT NULL CHECK(content_hash=private.visual_hash(payload)),
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,version),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE character_runs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 influencer_id uuid NOT NULL, character_config_version_id uuid NOT NULL, visual_config_version_id uuid NOT NULL,
 policy_id uuid, mode text NOT NULL CHECK(mode IN ('GENERATE','UPLOAD')), direction text,
 maximum_cost_usd numeric CHECK(maximum_cost_usd>0 AND maximum_cost_usd<=1000),
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 input_hash text NOT NULL CHECK(input_hash ~ '^[0-9a-f]{64}$'), request jsonb NOT NULL,
 status text NOT NULL DEFAULT 'CREATED' CHECK(status IN ('CREATED','GENERATING','AWAITING_APPROVAL','APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')),
 manifest jsonb, manifest_hash text CHECK(manifest_hash ~ '^[0-9a-f]{64}$'),
 resulting_visual_config_version_id uuid, error_category text,
 created_by uuid NOT NULL, correlation_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,id,influencer_id), UNIQUE(tenant_id,id,influencer_id,manifest_hash), UNIQUE(tenant_id,idempotency_key),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,character_config_version_id,influencer_id) REFERENCES character_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,visual_config_version_id) REFERENCES visual_config_versions(tenant_id,id),
 FOREIGN KEY(tenant_id,resulting_visual_config_version_id) REFERENCES visual_config_versions(tenant_id,id),
 FOREIGN KEY(tenant_id,policy_id) REFERENCES character_generation_policies(tenant_id,id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK(input_hash=private.visual_hash(request)),
 CHECK((manifest IS NULL)=(manifest_hash IS NULL)),
 CHECK(manifest IS NULL OR manifest_hash=private.visual_hash(manifest)),
 CHECK((mode='UPLOAD')=(maximum_cost_usd IS NULL AND policy_id IS NULL)),
 CHECK((status='APPROVED')=(resulting_visual_config_version_id IS NOT NULL))
);
CREATE TRIGGER billing_character_policy_guard BEFORE INSERT ON character_generation_policies FOR EACH ROW EXECUTE FUNCTION private.billing_platform_policy_guard();
CREATE TABLE character_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 character_run_id uuid NOT NULL, influencer_id uuid NOT NULL, attempt int NOT NULL CHECK(attempt=1),
 skill_identifier text NOT NULL DEFAULT 'character.create_reference', skill_version text NOT NULL DEFAULT '1.0.0',
 input_schema_version int NOT NULL DEFAULT 1 CHECK(input_schema_version=1), output_schema_version int NOT NULL DEFAULT 1 CHECK(output_schema_version=1),
 prompt_version text NOT NULL DEFAULT 'fictional-character-portrait-v1',
 provider text NOT NULL CHECK(provider IN ('gemini','deterministic')), model text NOT NULL,
 adapter text NOT NULL DEFAULT 'character-reference-v1', is_mock boolean NOT NULL DEFAULT false CHECK(NOT is_mock),
 input jsonb NOT NULL, input_hash text NOT NULL CHECK(input_hash=private.visual_hash(input)),
 status text NOT NULL CHECK(status IN ('RUNNING','SUCCEEDED','FAILED','UNKNOWN_OUTCOME')),
 expected_max_cost numeric NOT NULL CHECK(expected_max_cost>=0), actual_cost numeric CHECK(actual_cost>=0),
 spend_policy_id uuid, provider_usage jsonb, result jsonb, error_category text,
 retryable boolean NOT NULL DEFAULT false CHECK(NOT retryable),
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,character_run_id),
 FOREIGN KEY(tenant_id,character_run_id,influencer_id) REFERENCES character_runs(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,spend_policy_id) REFERENCES media_spend_policies(tenant_id,id),
 CHECK((provider='deterministic')=(expected_max_cost=0)),
 CHECK(provider<>'deterministic' OR (actual_cost IS NOT NULL AND actual_cost=0)),
 CHECK((status='RUNNING')=(ended_at IS NULL)),
 CHECK(ended_at IS NULL OR ended_at>=started_at)
);
CREATE TABLE character_approvals (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 character_run_id uuid NOT NULL, influencer_id uuid NOT NULL, manifest_hash text NOT NULL,
 decision text NOT NULL CHECK(decision IN ('APPROVE','REJECT')), checks jsonb NOT NULL,
 approver_id uuid NOT NULL, comment text CHECK(length(comment)<=2000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,character_run_id),
 FOREIGN KEY(tenant_id,character_run_id,influencer_id,manifest_hash) REFERENCES character_runs(tenant_id,id,influencer_id,manifest_hash),
 FOREIGN KEY(tenant_id,approver_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE character_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 character_run_id uuid NOT NULL, influencer_id uuid NOT NULL, actor_id uuid NOT NULL,
 correlation_id uuid NOT NULL, event_type text NOT NULL, details jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(tenant_id,id),
 FOREIGN KEY(tenant_id,character_run_id,influencer_id) REFERENCES character_runs(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,actor_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['character_generation_policies','character_runs','character_jobs','character_approvals','character_events'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant())',t);
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,mediaos_runtime',t);
  EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
 END LOOP;
 FOREACH t IN ARRAY ARRAY['character_generation_policies','character_approvals','character_events'] LOOP
  EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_record()',t);
 END LOOP;
END $$;

CREATE FUNCTION private.character_history() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Character history is immutable' USING ERRCODE='23514'; END IF;
 IF TG_TABLE_NAME='character_runs' THEN
  IF OLD.status IN ('APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')
  OR (to_jsonb(OLD)-ARRAY['status','manifest','manifest_hash','resulting_visual_config_version_id','error_category','updated_at'])
   IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','manifest','manifest_hash','resulting_visual_config_version_id','error_category','updated_at'])
  OR (OLD.manifest IS NOT NULL AND NEW.manifest IS DISTINCT FROM OLD.manifest) THEN
   RAISE EXCEPTION 'Character lineage and completed candidates are immutable' USING ERRCODE='23514'; END IF;
 ELSE
  IF OLD.status<>'RUNNING' OR (to_jsonb(OLD)-ARRAY['status','actual_cost','provider_usage','result','error_category','ended_at'])
   IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','actual_cost','provider_usage','result','error_category','ended_at']) THEN
   RAISE EXCEPTION 'Character attempts are immutable' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON character_runs FOR EACH ROW EXECUTE FUNCTION private.character_history();
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON character_jobs FOR EACH ROW EXECUTE FUNCTION private.character_history();

CREATE FUNCTION private.character_current(r public.character_runs) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF r.id IS NULL THEN RAISE EXCEPTION 'Character run not found' USING ERRCODE='P0002'; END IF;
 IF r.tenant_id IS DISTINCT FROM public.context_tenant() THEN RAISE EXCEPTION 'Tenant mismatch' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM public.influencers WHERE tenant_id=r.tenant_id AND id=r.influencer_id FOR UPDATE;
 IF r.character_config_version_id IS DISTINCT FROM (SELECT character_config_version_id FROM public.influencer_versions
  WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id ORDER BY version DESC LIMIT 1)
 OR r.visual_config_version_id IS DISTINCT FROM (SELECT id FROM public.visual_config_versions
  WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id ORDER BY version DESC LIMIT 1) THEN
  RAISE EXCEPTION 'Current exact character and visual revisions required' USING ERRCODE='23514'; END IF;
END $$;
CREATE FUNCTION private.character_event(r public.character_runs, label text, details jsonb) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 INSERT INTO public.character_events(tenant_id,character_run_id,influencer_id,actor_id,correlation_id,event_type,details)
 VALUES(r.tenant_id,r.id,r.influencer_id,public.context_principal(),r.correlation_id,label,details) $$;
CREATE FUNCTION private.character_manifest(m jsonb, provider_name text) RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF NOT private.media_keys(m,ARRAY['schema_version','image_sha256','size_bytes','mime_type','width','height','angle','provider','model'])
 OR m->'schema_version' IS DISTINCT FROM '1'::jsonb OR m->>'mime_type' IS DISTINCT FROM 'image/png'
 OR m->>'angle' IS DISTINCT FROM 'PORTRAIT' OR m->>'provider' IS DISTINCT FROM provider_name
 OR coalesce(m->>'image_sha256','') !~ '^[0-9a-f]{64}$'
 OR jsonb_typeof(m->'size_bytes') IS DISTINCT FROM 'number' OR jsonb_typeof(m->'width') IS DISTINCT FROM 'number' OR jsonb_typeof(m->'height') IS DISTINCT FROM 'number'
 OR coalesce(m->>'size_bytes','') !~ '^[1-9][0-9]{0,7}$' OR (m->>'size_bytes')::int>10000000
 OR coalesce(m->>'width','') !~ '^[0-9]{3,4}$' OR (m->>'width')::int NOT BETWEEN 512 AND 4096
 OR coalesce(m->>'height','') !~ '^[0-9]{3,4}$' OR (m->>'height')::int NOT BETWEEN 512 AND 4096
 OR m->>'model' IS DISTINCT FROM (CASE WHEN provider_name='gemini' THEN 'gemini-3.1-flash-image' ELSE 'validated-upload-v1' END) THEN
  RAISE EXCEPTION 'Invalid typed portrait manifest' USING ERRCODE='23514'; END IF;
END $$;

CREATE FUNCTION public.set_character_generation_policy(p jsonb) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result uuid; n int; checked timestamptz; amount numeric;
BEGIN
 IF NOT public.has_role('ADMIN') THEN RAISE EXCEPTION 'Administrator required' USING ERRCODE='42501'; END IF;
 IF NOT private.media_keys(p,ARRAY['schema_version','image_usd_per_image','price_reference','price_checked_at','enabled'])
 OR p->'schema_version' IS DISTINCT FROM '1'::jsonb OR jsonb_typeof(p->'enabled') IS DISTINCT FROM 'boolean'
 OR jsonb_typeof(p->'price_reference') IS DISTINCT FROM 'string' OR length(btrim(p->>'price_reference')) NOT BETWEEN 1 AND 1000 THEN
  RAISE EXCEPTION 'Invalid generation policy' USING ERRCODE='23514'; END IF;
 amount:=private.media_decimal(p,'image_usd_per_image',1000);
 IF amount<4.20 THEN RAISE EXCEPTION 'Reservation must cover conservative model token bounds' USING ERRCODE='23514'; END IF;
 checked:=private.media_utc(p,'price_checked_at');
 IF checked>clock_timestamp() OR checked<=clock_timestamp()-private.media_price_max_age() THEN
  RAISE EXCEPTION 'Reviewed current image prices required' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('character-policy:'||public.context_tenant()::text,0));
 SELECT coalesce(max(version),0)+1 INTO n FROM public.character_generation_policies WHERE tenant_id=public.context_tenant();
 INSERT INTO public.character_generation_policies(tenant_id,version,schema_version,payload,content_hash,created_by)
 VALUES(public.context_tenant(),n,1,p,private.visual_hash(p),public.context_principal()) RETURNING id INTO result;
 RETURN result;
END $$;

CREATE FUNCTION public.start_character_run(influencer uuid, character_id uuid, visual_id uuid, mode_name text, direction_text text,
 maxcost numeric, image_manifest jsonb, request_key text, correlation uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; cfg public.visual_config_versions; p public.character_generation_policies;
 request_input jsonb; rid uuid; jid uuid; paid numeric;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL
 OR mode_name NOT IN ('GENERATE','UPLOAD') OR mode_name IS NULL
 OR (direction_text IS NOT NULL AND (length(direction_text) NOT BETWEEN 1 AND 500 OR direction_text<>btrim(direction_text) OR direction_text ~ '[[:cntrl:]]'))
 OR (mode_name='UPLOAD' AND (maxcost IS NOT NULL OR image_manifest IS NULL))
 OR (mode_name='GENERATE' AND (maxcost IS NULL OR maxcost<=0 OR maxcost>1000 OR image_manifest IS NOT NULL)) THEN
  RAISE EXCEPTION 'Invalid character request' USING ERRCODE='23514'; END IF;
 request_input:=jsonb_build_object('schema_version',1,'influencer_id',influencer,'character_config_version_id',character_id,
  'visual_config_version_id',visual_id,'mode',mode_name,'direction',direction_text,'maximum_cost_usd',maxcost,'image_manifest',image_manifest);
 PERFORM pg_advisory_xact_lock(hashtextextended('character-create:'||public.context_tenant()::text||':'||request_key,0));
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND idempotency_key=request_key;
 IF r.id IS NOT NULL THEN
  IF r.input_hash<>private.visual_hash(request_input) THEN RAISE EXCEPTION 'Character idempotency conflict' USING ERRCODE='23505'; END IF;
  RETURN r.id;
 END IF;
 PERFORM 1 FROM public.influencers WHERE tenant_id=public.context_tenant() AND id=influencer FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Influencer not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=public.context_tenant() AND id=visual_id AND influencer_id=influencer;
 IF cfg.id IS NULL OR visual_id IS DISTINCT FROM (SELECT id FROM public.visual_config_versions WHERE tenant_id=public.context_tenant() AND influencer_id=influencer ORDER BY version DESC LIMIT 1)
 OR character_id IS DISTINCT FROM (SELECT character_config_version_id FROM public.influencer_versions WHERE tenant_id=public.context_tenant() AND influencer_id=influencer ORDER BY version DESC LIMIT 1) THEN
  RAISE EXCEPTION 'Current owned character and visual revisions required' USING ERRCODE='23514'; END IF;
 IF mode_name='UPLOAD' THEN PERFORM private.character_manifest(image_manifest,'upload');
 ELSE
  SELECT * INTO p FROM public.character_generation_policies WHERE tenant_id=public.context_tenant() ORDER BY version DESC LIMIT 1;
  IF p.id IS NULL OR p.payload->'enabled'<>'true'::jsonb OR private.media_utc(p.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age()
  OR (p.payload->>'image_usd_per_image')::numeric>maxcost THEN
   RAISE EXCEPTION 'Enabled reviewed image policy within explicit maximum cost required' USING ERRCODE='23514'; END IF;
  IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=public.context_tenant() AND influencer_id=influencer AND status IN ('GENERATING','UNKNOWN_OUTCOME')) THEN
   RAISE EXCEPTION 'Resolve the existing running or uncertain character request before new paid work' USING ERRCODE='23514'; END IF;
 END IF;
 INSERT INTO public.character_runs(tenant_id,influencer_id,character_config_version_id,visual_config_version_id,policy_id,mode,direction,
  maximum_cost_usd,idempotency_key,input_hash,request,status,manifest,manifest_hash,created_by,correlation_id)
 VALUES(public.context_tenant(),influencer,character_id,visual_id,p.id,mode_name,direction_text,maxcost,request_key,private.visual_hash(request_input),request_input,
  CASE WHEN mode_name='UPLOAD' THEN 'AWAITING_APPROVAL' ELSE 'CREATED' END,image_manifest,CASE WHEN image_manifest IS NULL THEN NULL ELSE private.visual_hash(image_manifest) END,public.context_principal(),correlation)
 RETURNING id INTO rid;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=rid;
 IF mode_name='UPLOAD' THEN
  INSERT INTO public.character_jobs(tenant_id,character_run_id,influencer_id,attempt,provider,model,input,input_hash,status,expected_max_cost,actual_cost,result,ended_at)
  VALUES(r.tenant_id,r.id,r.influencer_id,1,'deterministic','validated-upload-v1',request_input,private.visual_hash(request_input),'SUCCEEDED',0,0,image_manifest,clock_timestamp());
 END IF;
 PERFORM private.character_event(r,'CHARACTER_REQUEST_CREATED',jsonb_build_object('mode',r.mode,'input_hash',r.input_hash));
 RETURN rid;
END $$;

-- All three paid execution families share retained reservations and one UTC-day lock.
CREATE OR REPLACE FUNCTION private.guard_combined_media_spend() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b public.media_spend_policies; run_total numeric; day_total numeric; day_start timestamptz;
BEGIN
 IF NEW.expected_max_cost<=0 THEN RETURN NEW; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||NEW.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=NEW.tenant_id ORDER BY version DESC LIMIT 1;
 IF b.id IS NULL OR NEW.spend_policy_id IS DISTINCT FROM b.id OR NOT b.enabled OR b.expires_at<=clock_timestamp() THEN
  RAISE EXCEPTION 'An exact enabled unexpired media spend policy is required' USING ERRCODE='23514'; END IF;
 day_start:=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
 IF TG_TABLE_NAME='character_jobs' THEN
  SELECT coalesce(sum(expected_max_cost),0) INTO run_total FROM public.character_jobs WHERE tenant_id=NEW.tenant_id AND character_run_id=NEW.character_run_id;
 ELSE
  SELECT coalesce(sum(cost),0) INTO run_total FROM (
   SELECT expected_max_cost cost FROM public.media_jobs WHERE tenant_id=NEW.tenant_id AND media_run_id=NEW.media_run_id
   UNION ALL SELECT expected_max_cost FROM public.generated_visual_jobs WHERE tenant_id=NEW.tenant_id AND media_run_id=NEW.media_run_id) amounts;
 END IF;
 SELECT coalesce(sum(cost),0) INTO day_total FROM (
  SELECT expected_max_cost cost FROM public.media_jobs WHERE tenant_id=NEW.tenant_id AND started_at>=day_start
  UNION ALL SELECT expected_max_cost FROM public.generated_visual_jobs WHERE tenant_id=NEW.tenant_id AND started_at>=day_start
  UNION ALL SELECT expected_max_cost FROM public.character_jobs WHERE tenant_id=NEW.tenant_id AND started_at>=day_start) amounts;
 IF run_total+NEW.expected_max_cost>b.per_run_usd OR day_total+NEW.expected_max_cost>b.per_day_usd THEN
  RAISE EXCEPTION 'Combined media reservation exceeds the configured ceiling' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER combined_spend BEFORE INSERT ON character_jobs FOR EACH ROW EXECUTE FUNCTION private.guard_combined_media_spend();
CREATE TRIGGER billing_sandbox_character BEFORE INSERT ON character_jobs FOR EACH ROW EXECUTE FUNCTION private.billing_sandbox_guard();

CREATE FUNCTION public.reserve_character_job(runid uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; p public.character_generation_policies; b public.media_spend_policies; input_data jsonb; jid uuid; character jsonb;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 PERFORM private.character_current(r);
 IF r.mode<>'GENERATE' OR r.status<>'CREATED' OR EXISTS(SELECT 1 FROM public.character_jobs WHERE tenant_id=r.tenant_id AND character_run_id=r.id) THEN
  RAISE EXCEPTION 'A character generation attempt cannot be blindly replayed' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id AND id<>r.id AND status IN ('GENERATING','UNKNOWN_OUTCOME')) THEN
  RAISE EXCEPTION 'Resolve another running or uncertain identity attempt before paid work' USING ERRCODE='23514'; END IF;
 SELECT * INTO p FROM public.character_generation_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF p.id IS DISTINCT FROM r.policy_id OR p.payload->'enabled'<>'true'::jsonb
 OR private.media_utc(p.payload,'price_checked_at')>clock_timestamp() OR private.media_utc(p.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age()
 OR (p.payload->>'image_usd_per_image')::numeric>r.maximum_cost_usd THEN
  RAISE EXCEPTION 'Exact current reviewed policy and explicit budget required' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||r.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF b.id IS NULL OR NOT b.enabled OR b.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Enabled unexpired media spend policy required' USING ERRCODE='23514'; END IF;
 SELECT payload INTO character FROM public.character_config_versions WHERE tenant_id=r.tenant_id AND id=r.character_config_version_id AND influencer_id=r.influencer_id;
 input_data:=jsonb_build_object('schema_version',1,'model','gemini-3.1-flash-image','character',character,'direction',r.direction,
  'policy_hash',p.content_hash,'request_hash',r.input_hash,'character_config_version_id',r.character_config_version_id,'visual_config_version_id',r.visual_config_version_id);
 INSERT INTO public.character_jobs(tenant_id,character_run_id,influencer_id,attempt,provider,model,input,input_hash,status,expected_max_cost,spend_policy_id)
 VALUES(r.tenant_id,r.id,r.influencer_id,1,'gemini','gemini-3.1-flash-image',input_data,private.visual_hash(input_data),'RUNNING',(p.payload->>'image_usd_per_image')::numeric,b.id) RETURNING id INTO jid;
 UPDATE public.character_runs SET status='GENERATING',updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 PERFORM private.character_event(r,'CHARACTER_GENERATION_RESERVED',jsonb_build_object('job_id',jid,'provider','gemini','maximum_cost',p.payload->>'image_usd_per_image'));
 RETURN jid;
END $$;

CREATE FUNCTION public.finish_character_job(jobid uuid, image_manifest jsonb, usage_data jsonb) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE j public.character_jobs; r public.character_runs; current_identity boolean;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO j FROM public.character_jobs WHERE tenant_id=public.context_tenant() AND id=jobid FOR UPDATE;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=j.character_run_id FOR UPDATE;
 IF j.id IS NULL OR j.status<>'RUNNING' OR r.status<>'GENERATING' THEN RAISE EXCEPTION 'Running exact attempt required' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM public.influencers WHERE tenant_id=r.tenant_id AND id=r.influencer_id FOR UPDATE;
 current_identity:=r.character_config_version_id IS NOT DISTINCT FROM (SELECT character_config_version_id FROM public.influencer_versions
  WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id ORDER BY version DESC LIMIT 1)
  AND r.visual_config_version_id IS NOT DISTINCT FROM (SELECT id FROM public.visual_config_versions
  WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id ORDER BY version DESC LIMIT 1);
 PERFORM private.character_manifest(image_manifest,'gemini');
 IF usage_data IS NULL OR jsonb_typeof(usage_data)<>'object' OR octet_length(usage_data::text)>10000 THEN RAISE EXCEPTION 'Typed bounded provider telemetry required' USING ERRCODE='23514'; END IF;
 UPDATE public.character_jobs SET status='SUCCEEDED',result=image_manifest,provider_usage=usage_data,ended_at=clock_timestamp() WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.character_runs SET status=CASE WHEN current_identity THEN 'AWAITING_APPROVAL' ELSE 'BLOCKED' END,
  error_category=CASE WHEN current_identity THEN NULL ELSE 'STALE_IDENTITY' END,
  manifest=image_manifest,manifest_hash=private.visual_hash(image_manifest),updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 PERFORM private.character_event(r,'CHARACTER_GENERATED',jsonb_build_object('job_id',j.id,'manifest_hash',private.visual_hash(image_manifest)));
END $$;
CREATE FUNCTION public.fail_character_job(jobid uuid, category text, usage_data jsonb) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE j public.character_jobs; r public.character_runs; unknown boolean; state_name text;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO j FROM public.character_jobs WHERE tenant_id=public.context_tenant() AND id=jobid FOR UPDATE;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=j.character_run_id FOR UPDATE;
 IF j.id IS NULL OR r.id IS NULL OR j.status<>'RUNNING' OR r.status<>'GENERATING' OR category IS NULL OR category !~ '^[A-Z][A-Z0-9_]{0,79}$'
 OR (usage_data IS NOT NULL AND (jsonb_typeof(usage_data)<>'object' OR octet_length(usage_data::text)>10000)) THEN
  RAISE EXCEPTION 'Running exact attempt and safe failure category required' USING ERRCODE='23514'; END IF;
 unknown:=category IN ('UNKNOWN_OUTCOME','PROCESS_INTERRUPTED','LOCAL_EXECUTION_FAILED','INVALID_OUTPUT','INVALID_MEDIA_OUTPUT');
 state_name:=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' WHEN category IN ('POLICY_BLOCKED','MODERATION_BLOCKED') THEN 'BLOCKED' ELSE 'FAILED' END;
 UPDATE public.character_jobs SET status=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' ELSE 'FAILED' END,error_category=category,provider_usage=usage_data,ended_at=clock_timestamp() WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.character_runs SET status=state_name,error_category=category,updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 PERFORM private.character_event(r,'CHARACTER_GENERATION_FAILED',jsonb_build_object('job_id',j.id,'category',category,'state',state_name));
END $$;

CREATE FUNCTION public.review_character_run(runid uuid, digest text, decision_name text, checks jsonb, comment_text text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.character_runs; cfg public.visual_config_versions; aid uuid; vid uuid; n int;
BEGIN
 IF NOT public.has_role('APPROVER') THEN RAISE EXCEPTION 'Approver required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.character_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 PERFORM private.character_current(r);
 IF r.status<>'AWAITING_APPROVAL' OR r.manifest_hash IS DISTINCT FROM digest OR decision_name IS NULL OR decision_name NOT IN ('APPROVE','REJECT')
 OR (comment_text IS NOT NULL AND length(comment_text)>2000)
 OR NOT private.media_keys(checks,ARRAY['original_or_authorized','identity_matches','adult','no_text_or_logos'])
 OR EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE jsonb_typeof(value)<>'boolean')
 OR (decision_name='APPROVE' AND EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE value<>'true'::jsonb)) THEN
  RAISE EXCEPTION 'Exact candidate and complete identity and rights review required' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.character_runs WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id AND sequence>r.sequence
  AND status NOT IN ('REJECTED','BLOCKED','FAILED')) THEN RAISE EXCEPTION 'A newer candidate requires review' USING ERRCODE='23514'; END IF;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=r.tenant_id AND id=r.visual_config_version_id AND influencer_id=r.influencer_id;
 INSERT INTO public.character_approvals(tenant_id,character_run_id,influencer_id,manifest_hash,decision,checks,approver_id,comment)
 VALUES(r.tenant_id,r.id,r.influencer_id,digest,decision_name,checks,public.context_principal(),comment_text) RETURNING id INTO aid;
 IF decision_name='APPROVE' THEN
  SELECT coalesce(max(version),0)+1 INTO n FROM public.visual_config_versions WHERE tenant_id=r.tenant_id AND influencer_id=r.influencer_id;
  INSERT INTO public.visual_config_versions(tenant_id,influencer_id,version,schema_version,payload,content_hash,font_hashes,reference_sha256,reference_path,reference_metadata)
  VALUES(r.tenant_id,r.influencer_id,n,cfg.schema_version,cfg.payload,cfg.content_hash,cfg.font_hashes,r.manifest->>'image_sha256',
   'private-characters/'||r.tenant_id::text||'/'||r.influencer_id::text||'/'||(r.manifest->>'image_sha256')||'.png',
   jsonb_build_object('character_run_id',r.id,'approval_id',aid,'angle_coverage','[]'::jsonb,'provider',r.manifest->>'provider')) RETURNING id INTO vid;
 END IF;
 UPDATE public.character_runs SET status=CASE WHEN decision_name='APPROVE' THEN 'APPROVED' ELSE 'REJECTED' END,
  resulting_visual_config_version_id=vid,updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 PERFORM private.character_event(r,'CHARACTER_HUMAN_DECISION',jsonb_build_object('approval_id',aid,'decision',decision_name,'visual_config_version_id',vid,'manifest_hash',digest));
 RETURN aid;
END $$;

REVOKE ALL ON FUNCTION private.character_history(),private.character_current(public.character_runs),private.character_event(public.character_runs,text,jsonb),private.character_manifest(jsonb,text) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.set_character_generation_policy(jsonb),public.start_character_run(uuid,uuid,uuid,text,text,numeric,jsonb,text,uuid),public.reserve_character_job(uuid),public.finish_character_job(uuid,jsonb,jsonb),public.fail_character_job(uuid,text,jsonb),public.review_character_run(uuid,text,text,jsonb,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.set_character_generation_policy(jsonb),public.start_character_run(uuid,uuid,uuid,text,text,numeric,jsonb,text,uuid),public.reserve_character_job(uuid),public.finish_character_job(uuid,jsonb,jsonb),public.fail_character_job(uuid,text,jsonb),public.review_character_run(uuid,text,text,jsonb,text) TO mediaos_runtime;
