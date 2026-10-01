-- Illustrative generated cutaways never become factual evidence or grant approval.
-- Old speaking runs retain their existing manifest and approval schemas.
ALTER TABLE skill_runs DROP CONSTRAINT skill_runs_provider_check;
ALTER TABLE skill_runs ADD CONSTRAINT skill_runs_provider_check
 CHECK(provider IN ('mock','deterministic','elevenlabs','heygen','openai','instagram','gemini','higgsfield'));
-- 0010's unnamed replacement checks have PostgreSQL-generated names. Match the
-- precise provider/cost predicate rather than relying on a former constraint name.
DO $$ DECLARE c record; BEGIN
 FOR c IN SELECT conrelid::regclass relation,conname FROM pg_constraint WHERE conrelid IN ('public.skill_runs'::regclass,'public.cost_events'::regclass)
  AND contype='c' AND pg_get_constraintdef(oid) LIKE '%provider%' AND pg_get_constraintdef(oid) LIKE '%cost%' LOOP
  EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I',c.relation,c.conname);
 END LOOP;
END $$;
ALTER TABLE skill_runs ADD CONSTRAINT skill_runs_cost_check CHECK(
 (provider IN ('mock','deterministic') AND cost IS NOT NULL AND cost=0)
 OR (provider IN ('elevenlabs','heygen','openai','instagram','gemini','higgsfield') AND (cost IS NULL OR cost>=0)));
ALTER TABLE cost_events DROP CONSTRAINT cost_events_provider_check;
ALTER TABLE cost_events ADD CONSTRAINT cost_events_provider_check
 CHECK(provider IN ('mock','deterministic','elevenlabs','heygen','openai','instagram','gemini','higgsfield'));
ALTER TABLE cost_events ADD CONSTRAINT cost_events_cost_check CHECK(
 (provider IN ('mock','deterministic') AND cost IS NOT NULL AND cost=0)
 OR (provider IN ('elevenlabs','heygen','openai','instagram','gemini','higgsfield') AND (cost IS NULL OR cost>=0)));
DO $$ DECLARE c record; BEGIN
 FOR c IN SELECT conrelid::regclass relation,conname FROM pg_constraint WHERE conrelid IN ('public.skill_runs'::regclass,'public.cost_events'::regclass)
  AND contype='c' AND pg_get_constraintdef(oid) LIKE '%provider%' AND (pg_get_constraintdef(oid) LIKE '%input_tokens%' OR pg_get_constraintdef(oid) LIKE '%output_tokens%') LOOP
  EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I',c.relation,c.conname);
 END LOOP;
END $$;
ALTER TABLE skill_runs ADD CONSTRAINT skill_provider_token_presence CHECK(
 provider IN ('openai','gemini','higgsfield') OR (input_tokens IS NOT NULL AND output_tokens IS NOT NULL));
ALTER TABLE cost_events ADD CONSTRAINT cost_provider_input_tokens CHECK(
 (provider IN ('openai','gemini','higgsfield') AND (input_tokens IS NULL OR input_tokens>=0))
 OR (provider NOT IN ('openai','gemini','higgsfield') AND input_tokens IS NOT NULL AND input_tokens=0));
ALTER TABLE cost_events ADD CONSTRAINT cost_provider_output_tokens CHECK(
 (provider IN ('openai','gemini','higgsfield') AND (output_tokens IS NULL OR output_tokens>=0))
 OR (provider NOT IN ('openai','gemini','higgsfield') AND output_tokens IS NOT NULL AND output_tokens=0));
CREATE OR REPLACE FUNCTION private.guard_openai_write() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF current_user='mediaos_runtime' AND (NEW.provider IN ('openai','gemini','higgsfield') OR (TG_OP='UPDATE' AND OLD.provider IN ('openai','gemini','higgsfield'))) THEN
  RAISE EXCEPTION 'Model telemetry requires a guarded reservation' USING ERRCODE='42501'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION private.guard_text_ai_cost() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='DELETE' OR current_user='mediaos_runtime' OR OLD.provider NOT IN ('openai','gemini','higgsfield')
  OR OLD.input_tokens IS NOT NULL OR OLD.output_tokens IS NOT NULL
  OR (to_jsonb(OLD)-ARRAY['input_tokens','output_tokens']) IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['input_tokens','output_tokens']) THEN
  RAISE EXCEPTION 'Cost evidence is immutable' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;

CREATE TABLE generated_visual_profiles (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, visual_config_version_id uuid NOT NULL,
 version int NOT NULL CHECK(version>0), schema_version int NOT NULL CHECK(schema_version=1),
 payload jsonb NOT NULL, content_hash text NOT NULL CHECK(content_hash=private.visual_hash(payload)),
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,influencer_id,version),
 UNIQUE(tenant_id,id,influencer_id,visual_config_version_id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,visual_config_version_id,influencer_id) REFERENCES visual_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE generated_visual_runs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 media_run_id uuid NOT NULL, workflow_run_id uuid NOT NULL, influencer_id uuid NOT NULL,
 video_plan_id uuid NOT NULL, profile_id uuid NOT NULL, visual_config_version_id uuid NOT NULL,
 plan_hash text NOT NULL CHECK(plan_hash ~ '^[0-9a-f]{64}$'), script_hash text NOT NULL CHECK(script_hash ~ '^[0-9a-f]{64}$'),
 request jsonb NOT NULL, input_hash text NOT NULL CHECK(input_hash ~ '^[0-9a-f]{64}$'),
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 status text NOT NULL DEFAULT 'CREATED' CHECK(status IN ('CREATED','IMAGE_REVIEW','IMAGE_APPROVED','AWAITING_APPROVAL',
 'APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')),
 image_manifest jsonb, image_manifest_hash text, manifest jsonb, manifest_hash text,
 error_category text CHECK(error_category ~ '^[A-Z][A-Z0-9_]{0,79}$'),
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,media_run_id), UNIQUE(tenant_id,idempotency_key),
 UNIQUE(tenant_id,id,media_run_id,workflow_run_id), UNIQUE(tenant_id,id,image_manifest_hash), UNIQUE(tenant_id,id,manifest_hash),
 FOREIGN KEY(tenant_id,media_run_id,workflow_run_id) REFERENCES media_runs(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id) REFERENCES video_plans(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,profile_id,influencer_id,visual_config_version_id)
 REFERENCES generated_visual_profiles(tenant_id,id,influencer_id,visual_config_version_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK((image_manifest IS NULL)=(image_manifest_hash IS NULL)),
 CHECK(image_manifest IS NULL OR image_manifest_hash=private.visual_hash(image_manifest)),
 CHECK((manifest IS NULL)=(manifest_hash IS NULL)), CHECK(manifest IS NULL OR manifest_hash=private.visual_hash(manifest)),
 CHECK(status NOT IN ('IMAGE_REVIEW','IMAGE_APPROVED','AWAITING_APPROVAL','APPROVED') OR image_manifest IS NOT NULL),
 CHECK(status NOT IN ('AWAITING_APPROVAL','APPROVED') OR manifest IS NOT NULL)
);
CREATE TABLE generated_visual_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 generated_visual_run_id uuid NOT NULL, media_run_id uuid NOT NULL, workflow_run_id uuid NOT NULL,
 block_id text NOT NULL CHECK(block_id ~ '^[a-z][a-z0-9_]{0,49}$'),
 stage text NOT NULL CHECK(stage IN ('IMAGE_GENERATE','IMAGE_UPLOAD','VIDEO_SUBMIT','VIDEO_POLL','VIDEO_VALIDATE')),
 attempt int NOT NULL CHECK(attempt>=1 AND (stage='VIDEO_POLL' OR attempt<=3)),
 provider text NOT NULL CHECK(provider IN ('gemini','higgsfield','deterministic')),
 input jsonb NOT NULL, input_hash text NOT NULL CHECK(input_hash=private.visual_hash(input)),
 expected_max_cost numeric NOT NULL CHECK(expected_max_cost>=0), actual_cost numeric CHECK(actual_cost>=0),
 spend_policy_id uuid, skill_run_id uuid NOT NULL, request_id uuid NOT NULL DEFAULT gen_random_uuid(),
 status text NOT NULL CHECK(status IN ('RUNNING','SUCCEEDED','FAILED','UNKNOWN_OUTCOME')),
 retryable boolean NOT NULL DEFAULT false, retry_at timestamptz,
 error_category text CHECK(error_category ~ '^[A-Z][A-Z0-9_]{0,79}$'),
 failure_request_id text CHECK(failure_request_id ~ '^[A-Za-z0-9_.:-]{1,255}$'), provider_usage jsonb,
 result jsonb, result_hash text, started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,generated_visual_run_id,block_id,stage,attempt),
 UNIQUE(tenant_id,skill_run_id), UNIQUE(request_id),
 FOREIGN KEY(tenant_id,generated_visual_run_id,media_run_id,workflow_run_id)
 REFERENCES generated_visual_runs(tenant_id,id,media_run_id,workflow_run_id),
 FOREIGN KEY(tenant_id,skill_run_id,workflow_run_id) REFERENCES skill_runs(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,spend_policy_id) REFERENCES media_spend_policies(tenant_id,id),
 CHECK((status='RUNNING')=(ended_at IS NULL)), CHECK((status='SUCCEEDED')=(result IS NOT NULL)),
 CHECK((result IS NULL)=(result_hash IS NULL)), CHECK(result IS NULL OR result_hash=private.visual_hash(result)),
 CHECK(provider<>'deterministic' OR actual_cost=0),
 CHECK(provider='deterministic' OR actual_cost IS NULL)
);
CREATE TABLE generated_visual_approvals (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 generated_visual_run_id uuid NOT NULL, phase text NOT NULL CHECK(phase IN ('IMAGE','VIDEO')),
 manifest_hash text NOT NULL CHECK(manifest_hash ~ '^[0-9a-f]{64}$'),
 decision text NOT NULL CHECK(decision IN ('APPROVE','REJECT')), human_checks jsonb NOT NULL,
 approver_id uuid NOT NULL, comment text CHECK(length(comment)<=2000), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,generated_visual_run_id,phase),
 UNIQUE(tenant_id,id,generated_visual_run_id,manifest_hash),
 FOREIGN KEY(tenant_id,generated_visual_run_id) REFERENCES generated_visual_runs(tenant_id,id),
 FOREIGN KEY(tenant_id,approver_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE generated_visual_compositions (
 tenant_id uuid NOT NULL REFERENCES tenants, media_job_id uuid NOT NULL, media_run_id uuid NOT NULL,
 generated_visual_run_id uuid NOT NULL, manifest_hash text NOT NULL, approval_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(tenant_id,media_job_id),
 FOREIGN KEY(tenant_id,media_job_id) REFERENCES media_jobs(tenant_id,id),
 FOREIGN KEY(tenant_id,generated_visual_run_id,manifest_hash) REFERENCES generated_visual_runs(tenant_id,id,manifest_hash),
 FOREIGN KEY(tenant_id,approval_id,generated_visual_run_id,manifest_hash)
 REFERENCES generated_visual_approvals(tenant_id,id,generated_visual_run_id,manifest_hash),
 FOREIGN KEY(tenant_id,media_run_id) REFERENCES media_runs(tenant_id,id)
);
CREATE INDEX generated_visual_daily_spend ON generated_visual_jobs(tenant_id,started_at) WHERE expected_max_cost>0;
CREATE UNIQUE INDEX generated_visual_one_active_job ON generated_visual_jobs(tenant_id,generated_visual_run_id) WHERE status='RUNNING';
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON generated_visual_profiles FOR EACH ROW EXECUTE FUNCTION immutable_record();
CREATE TRIGGER billing_generated_profile_guard BEFORE INSERT ON generated_visual_profiles FOR EACH ROW EXECUTE FUNCTION private.billing_platform_policy_guard();
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON generated_visual_approvals FOR EACH ROW EXECUTE FUNCTION immutable_record();
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON generated_visual_compositions FOR EACH ROW EXECUTE FUNCTION immutable_record();
CREATE FUNCTION private.guard_generated_visual_history() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Generated visual history is immutable' USING ERRCODE='23514'; END IF;
 IF TG_TABLE_NAME='generated_visual_runs' THEN
  IF (to_jsonb(OLD)-ARRAY['status','image_manifest','image_manifest_hash','manifest','manifest_hash','error_category','updated_at'])
   IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','image_manifest','image_manifest_hash','manifest','manifest_hash','error_category','updated_at'])
   OR OLD.status IN ('APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')
   OR (OLD.image_manifest IS NOT NULL AND NEW.image_manifest IS DISTINCT FROM OLD.image_manifest)
   OR (OLD.manifest IS NOT NULL AND NEW.manifest IS DISTINCT FROM OLD.manifest) THEN
   RAISE EXCEPTION 'Generated visual lineage and completed manifests are immutable' USING ERRCODE='23514'; END IF;
 ELSE
  IF OLD.status<>'RUNNING' OR (to_jsonb(OLD)-ARRAY['status','result','result_hash','retryable','retry_at','error_category','failure_request_id','provider_usage','ended_at'])
   IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','result','result_hash','retryable','retry_at','error_category','failure_request_id','provider_usage','ended_at']) THEN
   RAISE EXCEPTION 'Generated visual attempts are immutable' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON generated_visual_runs FOR EACH ROW EXECUTE FUNCTION private.guard_generated_visual_history();
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON generated_visual_jobs FOR EACH ROW EXECUTE FUNCTION private.guard_generated_visual_history();
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['generated_visual_profiles','generated_visual_runs','generated_visual_jobs','generated_visual_approvals','generated_visual_compositions'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant())',t);
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,mediaos_runtime',t);
  EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
 END LOOP;
END $$;

-- Both old and new reservation entry points share one lock and one retained ledger.
CREATE FUNCTION private.guard_combined_media_spend() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b public.media_spend_policies; run_total numeric; day_total numeric; day_start timestamptz;
BEGIN
 IF NEW.expected_max_cost<=0 THEN RETURN NEW; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||NEW.tenant_id::text,0));
 SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=NEW.tenant_id ORDER BY version DESC LIMIT 1;
 IF b.id IS NULL OR NEW.spend_policy_id IS DISTINCT FROM b.id OR NOT b.enabled OR b.expires_at<=clock_timestamp() THEN
  RAISE EXCEPTION 'An exact enabled unexpired media spend policy is required' USING ERRCODE='23514'; END IF;
 day_start:=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
 SELECT coalesce(sum(cost),0) INTO run_total FROM (
  SELECT expected_max_cost cost FROM public.media_jobs WHERE tenant_id=NEW.tenant_id AND media_run_id=NEW.media_run_id
  UNION ALL SELECT expected_max_cost FROM public.generated_visual_jobs WHERE tenant_id=NEW.tenant_id AND media_run_id=NEW.media_run_id) amounts;
 SELECT coalesce(sum(cost),0) INTO day_total FROM (
  SELECT expected_max_cost cost FROM public.media_jobs WHERE tenant_id=NEW.tenant_id AND started_at>=day_start
  UNION ALL SELECT expected_max_cost FROM public.generated_visual_jobs WHERE tenant_id=NEW.tenant_id AND started_at>=day_start) amounts;
 IF run_total+NEW.expected_max_cost>b.per_run_usd OR day_total+NEW.expected_max_cost>b.per_day_usd THEN
  RAISE EXCEPTION 'Combined media reservation exceeds the configured ceiling' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER combined_spend BEFORE INSERT ON media_jobs FOR EACH ROW EXECUTE FUNCTION private.guard_combined_media_spend();
CREATE TRIGGER combined_spend BEFORE INSERT ON generated_visual_jobs FOR EACH ROW EXECUTE FUNCTION private.guard_combined_media_spend();

ALTER FUNCTION private.check_media_current(public.media_runs) RENAME TO check_media_current_0033;
CREATE FUNCTION private.check_generated_visual_current(g public.generated_visual_runs) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE m public.media_runs; p public.generated_visual_profiles; plan public.video_plans;
BEGIN
 IF g.tenant_id IS DISTINCT FROM public.context_tenant() THEN RAISE EXCEPTION 'Tenant mismatch' USING ERRCODE='42501'; END IF;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=g.tenant_id AND id=g.media_run_id;
 PERFORM private.check_media_current_0033(m);
 SELECT * INTO p FROM public.generated_visual_profiles WHERE tenant_id=g.tenant_id AND id=g.profile_id;
 SELECT * INTO plan FROM public.video_plans WHERE tenant_id=g.tenant_id AND id=g.video_plan_id;
 IF m.id IS NULL OR p.id IS NULL OR plan.id IS NULL OR m.video_plan_id IS DISTINCT FROM g.video_plan_id
  OR m.status IN ('REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')
  OR m.script_hash IS DISTINCT FROM g.script_hash OR plan.plan_hash IS DISTINCT FROM g.plan_hash
  OR m.workflow_run_id IS DISTINCT FROM g.workflow_run_id OR m.influencer_id IS DISTINCT FROM g.influencer_id
  OR m.visual_config_version_id IS DISTINCT FROM g.visual_config_version_id
  OR p.influencer_id IS DISTINCT FROM m.influencer_id OR p.visual_config_version_id IS DISTINCT FROM m.visual_config_version_id
  OR EXISTS(SELECT 1 FROM public.generated_visual_profiles newer WHERE newer.tenant_id=g.tenant_id AND newer.influencer_id=g.influencer_id AND newer.version>p.version) THEN
  RAISE EXCEPTION 'Current exact generated visual parent, plan, profile and portrait required' USING ERRCODE='23514'; END IF;
END $$;
CREATE FUNCTION private.check_generated_visual_approved(g public.generated_visual_runs) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE aid uuid;
BEGIN
 PERFORM private.check_generated_visual_current(g);
 SELECT id INTO aid FROM public.generated_visual_approvals WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id
  AND phase='VIDEO' AND manifest_hash=g.manifest_hash AND decision='APPROVE';
 IF g.status<>'APPROVED' OR aid IS NULL OR g.manifest->>'qa_status' IS DISTINCT FROM 'PASS' THEN
  RAISE EXCEPTION 'Exact current generated video QA and separate human approval required' USING ERRCODE='23514'; END IF;
 RETURN aid;
END $$;
CREATE FUNCTION private.check_media_current(r public.media_runs) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs;
BEGIN
 PERFORM private.check_media_current_0033(r);
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=r.tenant_id AND media_run_id=r.id;
 IF g.id IS NOT NULL THEN
  PERFORM private.check_generated_visual_current(g);
  IF g.status IN ('REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME') THEN
   RAISE EXCEPTION 'Rejected, blocked, failed or uncertain generated visuals require a new reviewed media request' USING ERRCODE='23514'; END IF;
  IF r.manifest IS NOT NULL THEN
   PERFORM private.check_generated_visual_approved(g);
   IF NOT EXISTS(SELECT 1 FROM public.generated_visual_compositions c JOIN public.media_jobs j
    ON j.tenant_id=c.tenant_id AND j.id=c.media_job_id WHERE c.tenant_id=r.tenant_id AND c.media_run_id=r.id
    AND c.generated_visual_run_id=g.id AND c.manifest_hash=g.manifest_hash AND j.stage='COMPOSE' AND j.status='SUCCEEDED'
    AND j.result_hash=r.manifest_hash) THEN
    RAISE EXCEPTION 'Final media lacks its exact reviewed generated visual composition binding' USING ERRCODE='23514'; END IF;
  END IF;
 END IF;
END $$;
CREATE FUNCTION private.bind_generated_visual_composition() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs; aid uuid;
BEGIN
 IF NEW.stage<>'COMPOSE' THEN RETURN NEW; END IF;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=NEW.tenant_id AND media_run_id=NEW.media_run_id FOR UPDATE;
 IF g.id IS NOT NULL THEN
  aid:=private.check_generated_visual_approved(g);
  INSERT INTO public.generated_visual_compositions(tenant_id,media_job_id,media_run_id,generated_visual_run_id,manifest_hash,approval_id)
  VALUES(NEW.tenant_id,NEW.id,NEW.media_run_id,g.id,g.manifest_hash,aid);
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER generated_composition AFTER INSERT ON media_jobs FOR EACH ROW EXECUTE FUNCTION private.bind_generated_visual_composition();

CREATE FUNCTION public.create_generated_visual_profile(iid uuid,visual uuid,p jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE cfg public.visual_config_versions; checked timestamptz; n int; result uuid;
BEGIN
 IF NOT public.has_role('ADMIN') THEN RAISE EXCEPTION 'Administrator required' USING ERRCODE='42501'; END IF;
 IF NOT private.media_keys(p,ARRAY['schema_version','image_model','video_model','image_usd_per_image','video_usd_per_second','price_reference','price_checked_at'])
  OR p->'schema_version' IS DISTINCT FROM '1'::jsonb OR p->>'image_model' IS DISTINCT FROM 'gemini-3.1-flash-image'
  OR p->>'video_model' IS DISTINCT FROM 'kling-video/v3.0/pro/image-to-video'
  OR jsonb_typeof(p->'price_reference') IS DISTINCT FROM 'string' OR length(btrim(p->>'price_reference')) NOT BETWEEN 1 AND 1000 THEN
  RAISE EXCEPTION 'Invalid generated visual profile' USING ERRCODE='23514'; END IF;
 IF private.media_decimal(p,'image_usd_per_image',1000)<4.20 THEN
  RAISE EXCEPTION 'Image reservation ceiling must cover bounded input, output and thought usage (at least USD 4.20)' USING ERRCODE='23514'; END IF;
 PERFORM private.media_decimal(p,'video_usd_per_second',1000);
 checked:=private.media_utc(p,'price_checked_at');
 IF checked>clock_timestamp() OR checked<=clock_timestamp()-private.media_price_max_age() THEN
  RAISE EXCEPTION 'Generated visual prices must have been checked within 30 days' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM public.influencers WHERE tenant_id=public.context_tenant() AND id=iid FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Influencer not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=public.context_tenant() AND id=visual AND influencer_id=iid;
 IF cfg.id IS NULL OR cfg.reference_sha256 IS NULL OR EXISTS(SELECT 1 FROM public.visual_config_versions
  WHERE tenant_id=cfg.tenant_id AND influencer_id=iid AND version>cfg.version) THEN
  RAISE EXCEPTION 'Latest owned visual reference required' USING ERRCODE='23514'; END IF;
 SELECT coalesce(max(version),0)+1 INTO n FROM public.generated_visual_profiles WHERE tenant_id=cfg.tenant_id AND influencer_id=iid;
 INSERT INTO public.generated_visual_profiles(tenant_id,influencer_id,visual_config_version_id,version,schema_version,payload,content_hash,created_by)
 VALUES(cfg.tenant_id,iid,visual,n,1,p,private.visual_hash(p),public.context_principal()) RETURNING id INTO result;
 RETURN result;
END $$;

CREATE FUNCTION private.generated_visual_success(rid uuid,bid text,s text) RETURNS jsonb
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT result FROM public.generated_visual_jobs WHERE tenant_id=public.context_tenant() AND generated_visual_run_id=rid
 AND block_id=bid AND stage=s AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1 $$;
CREATE FUNCTION private.validate_generated_visual_usage(p jsonb,model_name text) RETURNS void
 LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,public AS $$
DECLARE k text; detail jsonb;
BEGIN
 IF p IS NULL OR p='null'::jsonb THEN RETURN; END IF;
 IF jsonb_typeof(p) IS DISTINCT FROM 'object' OR NOT(p ?& ARRAY['input_tokens','output_tokens','total_tokens'])
  OR p-ARRAY['input_tokens','output_tokens','total_tokens','model','finish_reason','block_reason','usage_token_details']<>'{}'::jsonb
  OR octet_length(p::text)>8000 THEN RAISE EXCEPTION 'Bounded typed provider usage required' USING ERRCODE='23514'; END IF;
 FOREACH k IN ARRAY ARRAY['input_tokens','output_tokens','total_tokens'] LOOP
  IF p->k<>'null'::jsonb AND NOT private.media_integer(p,k,0,1000000000) THEN
   RAISE EXCEPTION 'Invalid provider token count' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF p ? 'model' AND p->'model'<>'null'::jsonb AND p->>'model' IS DISTINCT FROM model_name THEN
  RAISE EXCEPTION 'Provider usage model differs from the reserved model' USING ERRCODE='23514'; END IF;
 FOREACH k IN ARRAY ARRAY['finish_reason','block_reason'] LOOP
  IF p ? k AND p->k<>'null'::jsonb AND (jsonb_typeof(p->k) IS DISTINCT FROM 'string' OR p->>k !~ '^[A-Z][A-Z0-9_]{0,79}$') THEN
   RAISE EXCEPTION 'Bounded provider reason code required' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF p ? 'usage_token_details' AND p->'usage_token_details'<>'null'::jsonb THEN
  IF jsonb_typeof(p->'usage_token_details') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'usage_token_details')>8 THEN
   RAISE EXCEPTION 'Bounded modality token details required' USING ERRCODE='23514'; END IF;
  FOR detail IN SELECT value FROM jsonb_array_elements(p->'usage_token_details') LOOP
   IF NOT private.media_keys(detail,ARRAY['direction','modality','token_count'])
    OR jsonb_typeof(detail->'direction') IS DISTINCT FROM 'string' OR detail->>'direction' NOT IN ('INPUT','OUTPUT')
    OR jsonb_typeof(detail->'modality') IS DISTINCT FROM 'string' OR detail->>'modality' NOT IN ('TEXT','IMAGE','AUDIO','VIDEO','DOCUMENT')
    OR NOT private.media_integer(detail,'token_count',0,1000000000) THEN
    RAISE EXCEPTION 'Invalid modality token count' USING ERRCODE='23514'; END IF;
  END LOOP;
 END IF;
END $$;

CREATE FUNCTION public.reserve_generated_visual_job(rid uuid,blockid text,stage_name text,p jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs; m public.media_runs; cfg public.generated_visual_profiles; v public.visual_config_versions;
 b public.media_spend_policies; previous public.generated_visual_jobs; wid uuid; mid uuid; n int; shot jsonb; authored jsonb;
 character jsonb; image jsonb; uploaded jsonb; submitted jsonb; polled jsonb; derived jsonb; payload jsonb; intent jsonb;
 expected numeric:=0; provider_name text; model_name text; sid uuid; result uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id,media_run_id INTO wid,mid FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 IF g.id IS NULL THEN RAISE EXCEPTION 'Generated visual run not found' USING ERRCODE='P0002'; END IF;
 IF NOT private.media_keys(p,ARRAY['schema_version','run_input_hash']) OR p->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR p->>'run_input_hash' IS DISTINCT FROM g.input_hash OR stage_name IS NULL
  OR stage_name NOT IN ('IMAGE_GENERATE','IMAGE_UPLOAD','VIDEO_SUBMIT','VIDEO_POLL','VIDEO_VALIDATE') THEN
  RAISE EXCEPTION 'Exact generated visual stage input required' USING ERRCODE='23514'; END IF;
 PERFORM private.check_generated_visual_current(g);
 IF g.status NOT IN ('CREATED','IMAGE_APPROVED') OR m.manifest IS NOT NULL
  OR EXISTS(SELECT 1 FROM public.generated_visual_jobs WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND status IN ('RUNNING','UNKNOWN_OUTCOME')) THEN
  RAISE EXCEPTION 'Generated visual stage is completed, unreviewed, running or uncertain' USING ERRCODE='23514'; END IF;
 SELECT value INTO shot FROM jsonb_array_elements(g.request->'shots') WHERE value->>'block_id'=blockid;
 IF shot IS NULL THEN RAISE EXCEPTION 'Selected shot not found' USING ERRCODE='23514'; END IF;
 SELECT * INTO cfg FROM public.generated_visual_profiles WHERE tenant_id=g.tenant_id AND id=g.profile_id;
 SELECT * INTO v FROM public.visual_config_versions WHERE tenant_id=g.tenant_id AND id=g.visual_config_version_id;
 SELECT * INTO previous FROM public.generated_visual_jobs WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id
  AND block_id=blockid AND stage=stage_name ORDER BY attempt DESC LIMIT 1;
 n:=coalesce(previous.attempt,0)+1;
 IF (stage_name<>'VIDEO_POLL' AND n>3) OR previous.status='UNKNOWN_OUTCOME'
  OR (previous.status='FAILED' AND (NOT previous.retryable OR previous.retry_at>clock_timestamp()))
  OR (stage_name<>'VIDEO_POLL' AND previous.status='SUCCEEDED')
  OR (stage_name='VIDEO_POLL' AND previous.status='SUCCEEDED' AND previous.ended_at+make_interval(secs=>private.media_poll_delay(previous.attempt))>clock_timestamp()) THEN
  RAISE EXCEPTION 'Generated stage retry limit, completed checkpoint or cooldown prevents execution' USING ERRCODE='23514'; END IF;
 image:=private.generated_visual_success(g.id,blockid,'IMAGE_GENERATE'); uploaded:=private.generated_visual_success(g.id,blockid,'IMAGE_UPLOAD');
 submitted:=private.generated_visual_success(g.id,blockid,'VIDEO_SUBMIT'); polled:=private.generated_visual_success(g.id,blockid,'VIDEO_POLL');
 IF (stage_name='IMAGE_GENERATE' AND g.status<>'CREATED')
  OR (stage_name<>'IMAGE_GENERATE' AND (g.status<>'IMAGE_APPROVED' OR NOT EXISTS(SELECT 1 FROM public.generated_visual_approvals
   WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND phase='IMAGE' AND manifest_hash=g.image_manifest_hash AND decision='APPROVE')))
  OR (stage_name='IMAGE_UPLOAD' AND image IS NULL) OR (stage_name='VIDEO_SUBMIT' AND uploaded IS NULL)
  OR (stage_name='VIDEO_POLL' AND (submitted IS NULL OR polled->>'status' IN ('COMPLETED','FAILED','BLOCKED','CANCELED')))
  OR (stage_name='VIDEO_POLL' AND previous.id IS NULL AND (SELECT ended_at+interval '5 seconds' FROM public.generated_visual_jobs
   WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND block_id=blockid AND stage='VIDEO_SUBMIT' AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1)>clock_timestamp())
  OR (stage_name='VIDEO_VALIDATE' AND polled->>'status' IS DISTINCT FROM 'COMPLETED') THEN
  RAISE EXCEPTION 'Reviewed images and exact persisted upstream checkpoints required' USING ERRCODE='23514'; END IF;
 provider_name:=CASE WHEN stage_name='IMAGE_GENERATE' THEN 'gemini' WHEN stage_name='VIDEO_VALIDATE' THEN 'deterministic' ELSE 'higgsfield' END;
 model_name:=CASE WHEN stage_name='IMAGE_GENERATE' THEN cfg.payload->>'image_model' WHEN stage_name='VIDEO_VALIDATE' THEN 'ffmpeg' ELSE cfg.payload->>'video_model' END;
 expected:=CASE WHEN stage_name='IMAGE_GENERATE' THEN (cfg.payload->>'image_usd_per_image')::numeric
  WHEN stage_name='VIDEO_SUBMIT' THEN (shot->>'duration_seconds')::numeric*(cfg.payload->>'video_usd_per_second')::numeric ELSE 0 END;
 IF expected>0 THEN
  IF private.media_utc(cfg.payload,'price_checked_at')>clock_timestamp()
   OR private.media_utc(cfg.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age() THEN
   RAISE EXCEPTION 'Generated visual prices must have been checked within 30 days' USING ERRCODE='23514'; END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||g.tenant_id::text,0));
  SELECT * INTO b FROM public.media_spend_policies WHERE tenant_id=g.tenant_id ORDER BY version DESC LIMIT 1;
  IF b.id IS NULL OR NOT b.enabled OR b.expires_at<=clock_timestamp() THEN
   RAISE EXCEPTION 'Enabled unexpired administrator media spend policy required' USING ERRCODE='23514'; END IF;
 END IF;
 SELECT c.payload INTO character FROM public.workflow_runs w JOIN public.influencer_versions i
  ON i.tenant_id=w.tenant_id AND i.id=w.influencer_version_id JOIN public.character_config_versions c
  ON c.tenant_id=i.tenant_id AND c.id=i.character_config_version_id WHERE w.tenant_id=g.tenant_id AND w.id=g.workflow_run_id;
 SELECT value INTO authored FROM jsonb_array_elements(m.script->'shots') WHERE value->>'block_id'=blockid;
 derived:=jsonb_build_object('schema_version',1,'stage',stage_name,'block_id',blockid,'run_input_hash',g.input_hash,
  'script_hash',g.script_hash,'plan_hash',g.plan_hash,'profile_hash',cfg.content_hash,'visual_reference_sha256',v.reference_sha256,
  'direction',shot->>'direction','duration_seconds',shot->'duration_seconds','model',model_name,
  'prompt_context',jsonb_build_object('character',character,'script',m.script,'shot',authored,
   'instruction','Create an illustrative non-factual story cutaway using the owned portrait as identity reference. Preserve identity and style. Do not represent real events, evidence, eligibility or outcomes. Add no readable text, documents, logos or statistics. The approved narration and fact overlays stay unchanged. Human review is required.'),
  'image_sha256',image->>'image_sha256','image_url',uploaded->>'image_url','provider_request_id',submitted->>'request_id');
 IF stage_name='VIDEO_SUBMIT' THEN
  payload:=jsonb_build_object('image_url',uploaded->>'image_url','prompt',
   'Animate this approved illustrative non-factual cutaway with subtle natural motion. Preserve identity and composition; no readable text, logos, factual claims or new events. Direction: '||(shot->>'direction'),
   'duration',(shot->>'duration_seconds')::int);
  IF model_name='kling-video/v3.0/pro/image-to-video' THEN
   payload:=payload||jsonb_build_object('sound','off','cfg_scale',0.5,'multi_shots',false);
  ELSE payload:=payload||jsonb_build_object('resolution','1080p','prompt_extend',false,'negative_prompt','text, logos, statistics, real-event claims, altered identity'); END IF;
  intent:=jsonb_build_object('schema_version',1,'provider','higgsfield','method','POST','endpoint','/'||model_name,
   'idempotency_key','generated:'||g.id::text||':'||blockid,'payload',payload,'request_hash',private.visual_hash(payload));
  IF previous.id IS NOT NULL AND previous.input->'submission_intent' IS DISTINCT FROM intent THEN
   RAISE EXCEPTION 'Exact submission intent cannot change on retry' USING ERRCODE='23514'; END IF;
  derived:=derived||jsonb_build_object('submission_intent',intent);
 END IF;
 INSERT INTO public.skill_runs(tenant_id,workflow_run_id,skill_identifier,skill_version,input_schema_version,output_schema_version,
  provider,model,adapter,prompt_version,attempt,step_key,input_hash,status,cost,is_mock,input_tokens,output_tokens)
 VALUES(g.tenant_id,g.workflow_run_id,'media.generated_'||lower(stage_name),'1.0.0',1,1,provider_name,model_name,
  'generated-story-visuals-v1','illustrative-cutaway-v1',n,'generated:'||g.id::text||':'||blockid||':'||stage_name||CASE WHEN stage_name='VIDEO_POLL' THEN ':'||n::text ELSE '' END,
  private.visual_hash(derived),'RUNNING',CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,false,
  CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END) RETURNING id INTO sid;
 INSERT INTO public.cost_events(tenant_id,workflow_run_id,skill_run_id,provider,model,input_tokens,output_tokens,cost,currency,price_version)
 VALUES(g.tenant_id,g.workflow_run_id,sid,provider_name,model_name,CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,
  CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,
  'USD',CASE WHEN provider_name='deterministic' THEN 'deterministic-zero-v1' ELSE 'generated-visual-profile:'||cfg.id::text END);
 INSERT INTO public.generated_visual_jobs(tenant_id,generated_visual_run_id,media_run_id,workflow_run_id,block_id,stage,attempt,
  provider,input,input_hash,expected_max_cost,actual_cost,spend_policy_id,skill_run_id,status)
 VALUES(g.tenant_id,g.id,g.media_run_id,g.workflow_run_id,blockid,stage_name,n,provider_name,derived,private.visual_hash(derived),expected,
  CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,b.id,sid,'RUNNING') RETURNING id INTO result;
 PERFORM private.audit_media(m,'GENERATED_VISUAL_JOB_RESERVED',jsonb_build_object('generated_visual_run_id',g.id,
  'job_id',result,'skill_run_id',sid,'stage',stage_name,'block_id',blockid,'attempt',n,'expected_max_cost',expected,'spend_policy_id',b.id));
 RETURN result;
END $$;
CREATE FUNCTION public.start_generated_visual_run(mid uuid,profile uuid,p jsonb,key text,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE m public.media_runs; cfg public.generated_visual_profiles; plan public.video_plans; old public.generated_visual_runs; wid uuid; shot jsonb; result uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF key IS NULL OR length(key) NOT BETWEEN 1 AND 128 OR inputhash IS DISTINCT FROM private.visual_hash(jsonb_build_object('media_run_id',mid,'profile_id',profile,'request',p))
  OR NOT private.media_keys(p,ARRAY['schema_version','shots']) OR p->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR jsonb_typeof(p->'shots') IS DISTINCT FROM 'array' OR jsonb_array_length(p->'shots') NOT BETWEEN 1 AND 2 THEN
  RAISE EXCEPTION 'One or two exact illustrative shots and idempotent input required' USING ERRCODE='23514'; END IF;
 SELECT workflow_run_id INTO wid FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 IF m.id IS NULL THEN RAISE EXCEPTION 'Media run not found' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('generated-visual-create:'||m.tenant_id::text||':'||key,0));
 SELECT * INTO old FROM public.generated_visual_runs WHERE tenant_id=m.tenant_id AND idempotency_key=key;
 IF old.id IS NOT NULL THEN
  IF old.input_hash IS DISTINCT FROM inputhash THEN RAISE EXCEPTION 'Generated visual idempotency conflict' USING ERRCODE='23505'; END IF;
  RETURN old.id;
 END IF;
 PERFORM private.check_media_current_0033(m);
 IF m.video_plan_id IS NULL OR m.manifest IS NOT NULL OR m.status IN ('APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')
  OR EXISTS(SELECT 1 FROM public.media_jobs WHERE tenant_id=m.tenant_id AND media_run_id=m.id AND stage='COMPOSE')
  OR EXISTS(SELECT 1 FROM public.generated_visual_runs WHERE tenant_id=m.tenant_id AND media_run_id=m.id) THEN
  RAISE EXCEPTION 'An unfinished current planned media request without a generated bundle is required' USING ERRCODE='23514'; END IF;
 SELECT * INTO cfg FROM public.generated_visual_profiles WHERE tenant_id=m.tenant_id AND id=profile
  AND influencer_id=m.influencer_id AND visual_config_version_id=m.visual_config_version_id;
 IF cfg.id IS NULL OR EXISTS(SELECT 1 FROM public.generated_visual_profiles WHERE tenant_id=m.tenant_id AND influencer_id=m.influencer_id AND version>cfg.version) THEN
  RAISE EXCEPTION 'Latest matching generated visual profile required' USING ERRCODE='23514'; END IF;
 SELECT * INTO plan FROM public.video_plans WHERE tenant_id=m.tenant_id AND id=m.video_plan_id;
 IF (SELECT count(DISTINCT s->>'block_id') FROM jsonb_array_elements(p->'shots') s)<>jsonb_array_length(p->'shots') THEN
  RAISE EXCEPTION 'Shot selections must be unique' USING ERRCODE='23514'; END IF;
 FOR shot IN SELECT value FROM jsonb_array_elements(p->'shots') LOOP
  IF NOT private.media_keys(shot,ARRAY['block_id','direction','duration_seconds'])
   OR jsonb_typeof(shot->'block_id') IS DISTINCT FROM 'string' OR shot->>'block_id' !~ '^[a-z][a-z0-9_]{0,49}$'
   OR jsonb_typeof(shot->'direction') IS DISTINCT FROM 'string' OR length(shot->>'direction') NOT BETWEEN 1 AND 400
   OR shot->>'direction' IS DISTINCT FROM btrim(shot->>'direction') OR shot->>'direction' ~ '[[:cntrl:]]'
   OR shot->'duration_seconds' IS DISTINCT FROM '5'::jsonb
   OR NOT EXISTS(SELECT 1 FROM jsonb_array_elements(m.script->'shots') s WHERE s->>'block_id'=shot->>'block_id' AND s->>'kind' IN ('PRESENTER','FACT_CARD')) THEN
   RAISE EXCEPTION 'Selected existing shot and bounded illustrative direction required' USING ERRCODE='23514'; END IF;
 END LOOP;
 INSERT INTO public.generated_visual_runs(tenant_id,media_run_id,workflow_run_id,influencer_id,video_plan_id,profile_id,visual_config_version_id,
  plan_hash,script_hash,request,input_hash,idempotency_key,created_by)
 VALUES(m.tenant_id,m.id,m.workflow_run_id,m.influencer_id,m.video_plan_id,cfg.id,m.visual_config_version_id,
  plan.plan_hash,m.script_hash,p,inputhash,key,public.context_principal()) RETURNING id INTO result;
 PERFORM private.audit_media(m,'GENERATED_VISUAL_REQUEST_CREATED',jsonb_build_object('generated_visual_run_id',result,'input_hash',inputhash));
 RETURN result;
END $$;

CREATE FUNCTION private.generated_visual_url(p jsonb,k text) RETURNS boolean
 LANGUAGE sql IMMUTABLE SET search_path=pg_catalog,public AS $$
 SELECT coalesce(jsonb_typeof(p->k)='string' AND length(p->>k) BETWEEN 1 AND 8192
  AND p->>k ~ '^https://[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}/[^[:space:][:cntrl:]]*$'
  AND p->>k !~ '^https://[^/]*(@|:)' AND p->>k !~ '#',false) $$;
CREATE FUNCTION public.finish_generated_visual_job(jid uuid,result jsonb) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE j public.generated_visual_jobs; g public.generated_visual_runs; m public.media_runs; cfg public.generated_visual_profiles; v public.visual_config_versions;
 wid uuid; mid uuid; rid uuid; image jsonb; submitted jsonb; prepared_manifest jsonb; shots jsonb; usage jsonb; n int;
 completed timestamptz:=clock_timestamp(); nextstatus text;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id,media_run_id,generated_visual_run_id INTO wid,mid,rid FROM public.generated_visual_jobs WHERE tenant_id=public.context_tenant() AND id=jid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 SELECT * INTO j FROM public.generated_visual_jobs WHERE tenant_id=public.context_tenant() AND id=jid FOR UPDATE;
 IF j.id IS NULL THEN RAISE EXCEPTION 'Generated visual job not found' USING ERRCODE='P0002'; END IF;
 IF j.status<>'RUNNING' OR g.status NOT IN ('CREATED','IMAGE_APPROVED') THEN
  RAISE EXCEPTION 'Only an active generated visual attempt may complete' USING ERRCODE='23514'; END IF;
 PERFORM private.check_generated_visual_current(g);
 SELECT * INTO cfg FROM public.generated_visual_profiles WHERE tenant_id=g.tenant_id AND id=g.profile_id;
 SELECT * INTO v FROM public.visual_config_versions WHERE tenant_id=g.tenant_id AND id=g.visual_config_version_id;
 IF result IS NULL OR jsonb_typeof(result) IS DISTINCT FROM 'object' OR octet_length(result::text)>30000
  OR result->'schema_version' IS DISTINCT FROM '1'::jsonb OR result->>'block_id' IS DISTINCT FROM j.block_id THEN
  RAISE EXCEPTION 'Exact bounded generated visual result required' USING ERRCODE='23514'; END IF;
 nextstatus:=g.status; image:=private.generated_visual_success(g.id,j.block_id,'IMAGE_GENERATE');
 submitted:=private.generated_visual_success(g.id,j.block_id,'VIDEO_SUBMIT');
 CASE j.stage
 WHEN 'IMAGE_GENERATE' THEN
  IF g.status<>'CREATED' OR NOT private.media_keys(result,ARRAY['schema_version','provider','model','block_id','image_sha256','image_size_bytes','mime_type','width','height','request_id','provider_usage'])
   OR result->>'provider' IS DISTINCT FROM 'gemini' OR result->>'model' IS DISTINCT FROM cfg.payload->>'image_model'
   OR NOT private.media_digest(result,'image_sha256') OR NOT private.media_integer(result,'image_size_bytes',1,20000000)
   OR jsonb_typeof(result->'mime_type') IS DISTINCT FROM 'string' OR result->>'mime_type' NOT IN ('image/png','image/jpeg','image/webp')
   OR NOT private.media_integer(result,'width',720,4096) OR NOT private.media_integer(result,'height',1280,4096)
   OR (result->>'width')::numeric/(result->>'height')::numeric NOT BETWEEN 0.5 AND 0.625
   OR (result->'request_id'<>'null'::jsonb AND NOT private.media_identifier(result,'request_id')) THEN
   RAISE EXCEPTION 'Generated image differs from reserved story, model or bounded image contract' USING ERRCODE='23514'; END IF;
  usage:=result->'provider_usage'; PERFORM private.validate_generated_visual_usage(usage,j.input->>'model');
 WHEN 'IMAGE_UPLOAD' THEN
  IF NOT private.media_keys(result,ARRAY['schema_version','provider','block_id','image_sha256','image_url','request_id'])
   OR result->>'provider' IS DISTINCT FROM 'higgsfield' OR result->>'image_sha256' IS DISTINCT FROM image->>'image_sha256'
   OR NOT private.generated_visual_url(result,'image_url')
   OR (result->'request_id'<>'null'::jsonb AND NOT private.media_identifier(result,'request_id')) THEN
   RAISE EXCEPTION 'Uploaded image must match the reviewed owned keyframe' USING ERRCODE='23514'; END IF;
 WHEN 'VIDEO_SUBMIT' THEN
  IF NOT private.media_keys(result,ARRAY['schema_version','provider','model','block_id','request_id','status'])
   OR result->>'provider' IS DISTINCT FROM 'higgsfield' OR result->>'model' IS DISTINCT FROM cfg.payload->>'video_model'
   OR NOT private.media_identifier(result,'request_id') OR jsonb_typeof(result->'status') IS DISTINCT FROM 'string'
   OR result->>'status' NOT IN ('QUEUED','RUNNING') THEN
   RAISE EXCEPTION 'Exact submitted generated video receipt required' USING ERRCODE='23514'; END IF;
 WHEN 'VIDEO_POLL' THEN
  IF NOT private.media_keys(result,ARRAY['schema_version','provider','block_id','request_id','status','output_url','error_category'])
   OR result->>'provider' IS DISTINCT FROM 'higgsfield' OR result->>'request_id' IS DISTINCT FROM submitted->>'request_id'
   OR jsonb_typeof(result->'status') IS DISTINCT FROM 'string' OR result->>'status' NOT IN ('QUEUED','RUNNING','COMPLETED','FAILED','BLOCKED','CANCELED')
   OR (result->>'status'='COMPLETED' AND (NOT private.generated_visual_url(result,'output_url') OR result->'error_category'<>'null'::jsonb))
   OR (result->>'status'<>'COMPLETED' AND result->'output_url'<>'null'::jsonb)
   OR (result->>'status' IN ('QUEUED','RUNNING') AND result->'error_category'<>'null'::jsonb)
   OR (result->>'status' IN ('FAILED','BLOCKED','CANCELED') AND (jsonb_typeof(result->'error_category') IS DISTINCT FROM 'string'
    OR result->>'error_category' NOT IN ('GENERATION_FAILED','MODERATION_BLOCKED','GENERATION_CANCELED'))) THEN
   RAISE EXCEPTION 'Exact generated video status receipt required' USING ERRCODE='23514'; END IF;
  IF result->>'status' IN ('FAILED','BLOCKED','CANCELED') THEN
   nextstatus:=CASE WHEN result->>'status'='BLOCKED' THEN 'BLOCKED' ELSE 'FAILED' END;
  END IF;
 WHEN 'VIDEO_VALIDATE' THEN
  IF NOT private.media_keys(result,ARRAY['schema_version','provider','block_id','image_sha256','video_sha256','video_size_bytes','duration_seconds','width','height','fps','video_codec','audio_present','qa_status',
   'source_video_sha256','source_video_size_bytes','source_width','source_height','normalization'])
   OR result->>'provider' IS DISTINCT FROM 'deterministic' OR result->>'image_sha256' IS DISTINCT FROM image->>'image_sha256'
   OR NOT private.media_digest(result,'video_sha256') OR NOT private.media_integer(result,'video_size_bytes',1,50000000)
   OR NOT private.media_digest(result,'source_video_sha256') OR NOT private.media_integer(result,'source_video_size_bytes',1,50000000)
   OR NOT private.media_integer(result,'source_width',720,4096) OR NOT private.media_integer(result,'source_height',1280,4096)
   OR (result->>'source_width')::numeric/(result->>'source_height')::numeric NOT BETWEEN 0.5 AND 0.625
   OR result->>'normalization' IS DISTINCT FROM 'vertical-center-crop-v1'
   OR NOT private.media_duration(result,'duration_seconds') OR (result->>'duration_seconds')::numeric NOT BETWEEN 4.95 AND 5.05
   OR result->'width' IS DISTINCT FROM '1080'::jsonb OR result->'height' IS DISTINCT FROM '1920'::jsonb
   OR result->'fps' IS DISTINCT FROM '24'::jsonb OR result->>'video_codec' IS DISTINCT FROM 'h264'
   OR result->'audio_present' IS DISTINCT FROM 'false'::jsonb OR result->>'qa_status' IS DISTINCT FROM 'PASS' THEN
   RAISE EXCEPTION 'Generated video fails the exact silent cutaway technical contract' USING ERRCODE='23514'; END IF;
 ELSE RAISE EXCEPTION 'Unsupported generated visual stage' USING ERRCODE='23514'; END CASE;
 UPDATE public.generated_visual_jobs SET status='SUCCEEDED',result=finish_generated_visual_job.result,
  result_hash=private.visual_hash(finish_generated_visual_job.result),provider_usage=usage,ended_at=completed WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.skill_runs SET status='SUCCEEDED',output=finish_generated_visual_job.result,ended_at=completed,
  latency_ms=greatest(0,extract(epoch FROM completed-started_at)*1000),asset_version_id=m.asset_version_id,research_version_id=m.research_version_id,
  input_tokens=CASE WHEN j.provider='deterministic' THEN 0 ELSE (usage->>'input_tokens')::int END,
  output_tokens=CASE WHEN j.provider='deterministic' THEN 0 ELSE (usage->>'output_tokens')::int END WHERE tenant_id=j.tenant_id AND id=j.skill_run_id;
 IF j.provider<>'deterministic' THEN
  UPDATE public.cost_events SET input_tokens=(usage->>'input_tokens')::int,output_tokens=(usage->>'output_tokens')::int
   WHERE tenant_id=j.tenant_id AND skill_run_id=j.skill_run_id;
 END IF;
 IF j.stage='IMAGE_GENERATE' THEN
  SELECT count(DISTINCT block_id) INTO n FROM public.generated_visual_jobs WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND stage='IMAGE_GENERATE' AND status='SUCCEEDED';
  IF n=jsonb_array_length(g.request->'shots') THEN
   SELECT jsonb_agg(jsonb_build_object('block_id',s->>'block_id','direction',s->>'direction','duration_seconds',s->'duration_seconds',
    'image',private.generated_visual_success(g.id,s->>'block_id','IMAGE_GENERATE')) ORDER BY ord) INTO shots
    FROM jsonb_array_elements(g.request->'shots') WITH ORDINALITY selected(s,ord);
   prepared_manifest:=jsonb_build_object('schema_version',1,'generated_visual_run_id',g.id,'media_run_id',g.media_run_id,'video_plan_id',g.video_plan_id,
    'plan_hash',g.plan_hash,'script_hash',g.script_hash,'profile_id',g.profile_id,'profile_hash',cfg.content_hash,'visual_reference_sha256',v.reference_sha256,
    'illustrative',true,'shots',shots);
   UPDATE public.generated_visual_runs SET status='IMAGE_REVIEW',image_manifest=prepared_manifest,image_manifest_hash=private.visual_hash(prepared_manifest),updated_at=completed
    WHERE tenant_id=g.tenant_id AND id=g.id;
  END IF;
 ELSIF j.stage='VIDEO_VALIDATE' THEN
  SELECT count(DISTINCT block_id) INTO n FROM public.generated_visual_jobs WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND stage='VIDEO_VALIDATE' AND status='SUCCEEDED';
  IF n=jsonb_array_length(g.request->'shots') THEN
   SELECT jsonb_agg(jsonb_build_object('block_id',s->>'block_id','duration_seconds',s->'duration_seconds',
    'image_sha256',private.generated_visual_success(g.id,s->>'block_id','IMAGE_GENERATE')->>'image_sha256',
    'video',private.generated_visual_success(g.id,s->>'block_id','VIDEO_VALIDATE')) ORDER BY ord) INTO shots
    FROM jsonb_array_elements(g.request->'shots') WITH ORDINALITY selected(s,ord);
   prepared_manifest:=jsonb_build_object('schema_version',1,'generated_visual_run_id',g.id,'media_run_id',g.media_run_id,'video_plan_id',g.video_plan_id,
    'plan_hash',g.plan_hash,'script_hash',g.script_hash,'image_manifest_hash',g.image_manifest_hash,'qa_status','PASS','illustrative',true,'shots',shots);
   UPDATE public.generated_visual_runs SET status='AWAITING_APPROVAL',manifest=prepared_manifest,manifest_hash=private.visual_hash(prepared_manifest),updated_at=completed
    WHERE tenant_id=g.tenant_id AND id=g.id;
  END IF;
 ELSIF nextstatus<>g.status THEN
  UPDATE public.generated_visual_runs SET status=nextstatus,error_category=result->>'error_category',updated_at=completed WHERE tenant_id=g.tenant_id AND id=g.id;
 END IF;
 PERFORM private.audit_media(m,'GENERATED_VISUAL_JOB_COMPLETED',jsonb_build_object('generated_visual_run_id',g.id,
  'job_id',j.id,'block_id',j.block_id,'stage',j.stage,'result_hash',private.visual_hash(result)));
END $$;

CREATE FUNCTION public.fail_generated_visual_job(jid uuid,category text,retryable boolean,unknown boolean,delay_seconds int,provider_request_id text,
 provider_usage jsonb DEFAULT NULL) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE j public.generated_visual_jobs; g public.generated_visual_runs; m public.media_runs; wid uuid; mid uuid; rid uuid;
 completed timestamptz:=clock_timestamp(); safe_retry boolean; retry_time timestamptz; nextstatus text;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF category IS NULL OR category !~ '^[A-Z][A-Z0-9_]{0,79}$' OR retryable IS NULL OR unknown IS NULL OR (unknown AND retryable)
  OR (delay_seconds IS NOT NULL AND delay_seconds NOT BETWEEN 0 AND 86400)
  OR (provider_request_id IS NOT NULL AND provider_request_id !~ '^[A-Za-z0-9_.:-]{1,255}$') THEN
  RAISE EXCEPTION 'Safe bounded generated visual failure required' USING ERRCODE='23514'; END IF;
 SELECT workflow_run_id,media_run_id,generated_visual_run_id INTO wid,mid,rid FROM public.generated_visual_jobs WHERE tenant_id=public.context_tenant() AND id=jid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 SELECT * INTO j FROM public.generated_visual_jobs WHERE tenant_id=public.context_tenant() AND id=jid FOR UPDATE;
 IF j.id IS NULL THEN RAISE EXCEPTION 'Generated visual job not found' USING ERRCODE='P0002'; END IF;
 IF j.status<>'RUNNING' OR g.status NOT IN ('CREATED','IMAGE_APPROVED') THEN
  RAISE EXCEPTION 'Only an active generated visual job may fail' USING ERRCODE='23514'; END IF;
 IF j.provider='deterministic' AND (provider_request_id IS NOT NULL OR provider_usage IS NOT NULL) THEN
  RAISE EXCEPTION 'Provider telemetry cannot be assigned to deterministic validation' USING ERRCODE='23514'; END IF;
 PERFORM private.validate_generated_visual_usage(provider_usage,j.input->>'model');
 IF j.stage IN ('IMAGE_GENERATE','VIDEO_SUBMIT') AND retryable AND category<>'RATE_LIMITED' THEN
  RAISE EXCEPTION 'Paid attempts may retry only an explicit rejected rate limit' USING ERRCODE='23514'; END IF;
 IF j.stage='VIDEO_POLL' AND NOT retryable THEN unknown:=true; END IF;
 IF j.stage IN ('IMAGE_GENERATE','VIDEO_SUBMIT') AND category IN ('PROCESS_INTERRUPTED','LOCAL_EXECUTION_FAILED','INVALID_OUTPUT','INVALID_MEDIA_OUTPUT','POLICY_BLOCKED') THEN
  unknown:=true; retryable:=false;
 END IF;
 safe_retry:=retryable AND NOT unknown AND (j.stage='VIDEO_POLL' OR j.attempt<3) AND category<>'MODERATION_BLOCKED';
 IF safe_retry THEN retry_time:=completed+make_interval(secs=>greatest(coalesce(delay_seconds,0),
  CASE WHEN j.stage='VIDEO_POLL' THEN private.media_poll_delay(j.attempt) ELSE least(60,power(2,least(j.attempt-1,6))::int) END)); END IF;
 nextstatus:=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' WHEN category IN ('POLICY_BLOCKED','MODERATION_BLOCKED') THEN 'BLOCKED' WHEN safe_retry THEN g.status ELSE 'FAILED' END;
 UPDATE public.generated_visual_jobs SET status=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' ELSE 'FAILED' END,retryable=safe_retry,retry_at=retry_time,
  error_category=category,failure_request_id=provider_request_id,provider_usage=fail_generated_visual_job.provider_usage,ended_at=completed WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.skill_runs SET status='FAILED',ended_at=completed,latency_ms=greatest(0,extract(epoch FROM completed-started_at)*1000),
  error_category=category,retryable=safe_retry,retry_at=retry_time,input_tokens=CASE WHEN j.provider='deterministic' THEN 0 ELSE (provider_usage->>'input_tokens')::int END,
  output_tokens=CASE WHEN j.provider='deterministic' THEN 0 ELSE (provider_usage->>'output_tokens')::int END WHERE tenant_id=j.tenant_id AND id=j.skill_run_id;
 IF j.provider<>'deterministic' THEN UPDATE public.cost_events SET input_tokens=(provider_usage->>'input_tokens')::int,output_tokens=(provider_usage->>'output_tokens')::int
  WHERE tenant_id=j.tenant_id AND skill_run_id=j.skill_run_id; END IF;
 UPDATE public.generated_visual_runs SET status=nextstatus,error_category=category,updated_at=completed WHERE tenant_id=g.tenant_id AND id=g.id;
 PERFORM private.audit_media(m,'GENERATED_VISUAL_JOB_FAILED',jsonb_build_object('generated_visual_run_id',g.id,'job_id',j.id,
  'block_id',j.block_id,'stage',j.stage,'category',category,'retryable',safe_retry,'unknown_outcome',unknown,'provider_request_id',provider_request_id));
END $$;

CREATE FUNCTION public.review_generated_visual_run(rid uuid,phase_name text,digest text,decision text,checks jsonb,comment text DEFAULT NULL) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs; m public.media_runs; wid uuid; mid uuid; expected_hash text; result uuid;
BEGIN
 IF NOT public.has_role('APPROVER') THEN RAISE EXCEPTION 'Approver required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id,media_run_id INTO wid,mid FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 IF g.id IS NULL THEN RAISE EXCEPTION 'Generated visual run not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_generated_visual_current(g);
 expected_hash:=CASE phase_name WHEN 'IMAGE' THEN g.image_manifest_hash WHEN 'VIDEO' THEN g.manifest_hash END;
 IF phase_name IS NULL OR phase_name NOT IN ('IMAGE','VIDEO') OR expected_hash IS NULL OR expected_hash IS DISTINCT FROM digest
  OR (phase_name='IMAGE' AND g.status<>'IMAGE_REVIEW') OR (phase_name='VIDEO' AND (g.status<>'AWAITING_APPROVAL' OR g.manifest->>'qa_status' IS DISTINCT FROM 'PASS'))
  OR decision IS NULL OR decision NOT IN ('APPROVE','REJECT') OR length(comment)>2000
  OR NOT private.media_keys(checks,CASE WHEN phase_name='IMAGE' THEN ARRAY['identity','illustrative_non_factual','no_text_or_logos','story_fit']
   ELSE ARRAY['identity','illustrative_non_factual','no_text_or_logos','story_fit','motion','continuity'] END)
  OR EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE jsonb_typeof(value)<>'boolean')
  OR (decision='APPROVE' AND EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE value<>'true'::jsonb)) THEN
  RAISE EXCEPTION 'Exact current manifest and complete separate human visual review required' USING ERRCODE='23514'; END IF;
 INSERT INTO public.generated_visual_approvals(tenant_id,generated_visual_run_id,phase,manifest_hash,decision,human_checks,approver_id,comment)
 VALUES(g.tenant_id,g.id,phase_name,digest,decision,checks,public.context_principal(),comment) RETURNING id INTO result;
 UPDATE public.generated_visual_runs SET status=CASE WHEN decision='REJECT' THEN 'REJECTED' WHEN phase_name='IMAGE' THEN 'IMAGE_APPROVED' ELSE 'APPROVED' END,
  updated_at=clock_timestamp() WHERE tenant_id=g.tenant_id AND id=g.id;
 PERFORM private.audit_media(m,'GENERATED_VISUAL_HUMAN_DECISION',jsonb_build_object('generated_visual_run_id',g.id,'phase',phase_name,
  'approval_id',result,'manifest_hash',digest,'decision',decision));
 RETURN result;
END $$;
CREATE FUNCTION public.generated_visual_current(rid uuid) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs;
BEGIN
 IF NOT(public.has_role('OPERATOR') OR public.has_role('APPROVER') OR public.has_role('ADMIN')) THEN RETURN false; END IF;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid;
 IF g.id IS NULL THEN RETURN false; END IF;
 PERFORM private.check_generated_visual_current(g); RETURN true;
EXCEPTION WHEN check_violation OR foreign_key_violation THEN RETURN false;
END $$;
CREATE FUNCTION public.check_generated_visual_access(rid uuid,phase_name text,require_approved boolean DEFAULT false) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE g public.generated_visual_runs; wid uuid; mid uuid; manifest jsonb;
BEGIN
 IF NOT(public.has_role('OPERATOR') OR public.has_role('APPROVER') OR public.has_role('ADMIN')) THEN
  RAISE EXCEPTION 'Authenticated generated media access required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id,media_run_id INTO wid,mid FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 PERFORM 1 FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=mid FOR UPDATE;
 SELECT * INTO g FROM public.generated_visual_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 IF g.id IS NULL THEN RAISE EXCEPTION 'Generated visual run not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_generated_visual_current(g);
 IF phase_name IS NULL OR phase_name NOT IN ('IMAGE','VIDEO') OR require_approved IS NULL OR g.status IN ('REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME') THEN
  RAISE EXCEPTION 'Current passing generated media required' USING ERRCODE='23514'; END IF;
 manifest:=CASE phase_name WHEN 'IMAGE' THEN g.image_manifest ELSE g.manifest END;
 IF manifest IS NULL OR (require_approved AND NOT EXISTS(SELECT 1 FROM public.generated_visual_approvals
  WHERE tenant_id=g.tenant_id AND generated_visual_run_id=g.id AND phase=phase_name AND decision='APPROVE'
  AND manifest_hash=CASE phase_name WHEN 'IMAGE' THEN g.image_manifest_hash ELSE g.manifest_hash END)) THEN
  RAISE EXCEPTION 'Exact saved manifest and required human approval unavailable' USING ERRCODE='23514'; END IF;
 RETURN manifest;
END $$;

-- A keyframe consumes the same customer VIDEO operation as the first speech call.
-- Owner exemption still leaves the independent provider spend policy in force.
CREATE FUNCTION private.billing_generated_visual_guard() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE m public.media_runs; uid uuid; cap int; measured numeric;
BEGIN
 IF TG_TABLE_NAME='generated_visual_runs' THEN
  IF NEW.status='UNKNOWN_OUTCOME' THEN PERFORM private.billing_finish(NEW.tenant_id,'VIDEO',NEW.media_run_id,'UNKNOWN_OUTCOME'); END IF;
  IF NEW.status IN ('FAILED','BLOCKED') AND OLD.status IS DISTINCT FROM NEW.status THEN
   -- A definite execution failure ends its parent request and reuses the existing
   -- uncertainty-aware quota guard. Human rejection keeps its separate policy.
   UPDATE public.media_runs SET status=NEW.status,error_category=NEW.error_category,
    updated_at=clock_timestamp(),ended_at=clock_timestamp()
    WHERE tenant_id=NEW.tenant_id AND id=NEW.media_run_id
    AND status NOT IN ('APPROVED','REJECTED','AWAITING_APPROVAL','FAILED','BLOCKED','UNKNOWN_OUTCOME');
  END IF;
  RETURN NEW;
 END IF;
 SELECT * INTO m FROM public.media_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.media_run_id;
 IF NEW.stage IN ('VIDEO_POLL','VIDEO_VALIDATE') THEN
  SELECT id INTO uid FROM private.billing_usage WHERE tenant_id=m.tenant_id AND kind='VIDEO' AND operation_id=m.id AND status='RESERVED';
  IF EXISTS(SELECT 1 FROM private.billing_tenants WHERE tenant_id=m.tenant_id) AND uid IS NULL THEN
   RAISE EXCEPTION 'Existing video allowance reservation required for free cutaway completion' USING ERRCODE='23514'; END IF;
 ELSE
  IF public.video_allowance(m.influencer_id,m.id)->'can_generate' IS DISTINCT FROM 'true'::jsonb THEN
   RAISE EXCEPTION 'Available live video allowance required before generated provider work' USING ERRCODE='23514'; END IF;
  uid:=private.billing_reserve(m.tenant_id,m.influencer_id,'VIDEO',m.id);
  SELECT duration_limit INTO cap FROM private.billing_usage WHERE id=uid;
  SELECT (result->>'duration_seconds')::numeric INTO measured FROM public.media_jobs
   WHERE tenant_id=m.tenant_id AND media_run_id=m.id AND stage='SPEECH' AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1;
  IF cap IS NOT NULL AND ((measured IS NULL AND length(m.script->>'text')>cap*10) OR measured>cap) THEN
   RAISE EXCEPTION 'Exact narration exceeds the customer video allowance' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER billing_generated_visual_job_guard BEFORE INSERT ON generated_visual_jobs FOR EACH ROW EXECUTE FUNCTION private.billing_generated_visual_guard();
CREATE TRIGGER billing_generated_visual_result_guard BEFORE UPDATE OF status ON generated_visual_runs FOR EACH ROW EXECUTE FUNCTION private.billing_generated_visual_guard();

CREATE FUNCTION private.generated_visual_uncertain(tid uuid,mid uuid) RETURNS boolean
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.generated_visual_jobs j WHERE j.tenant_id=tid AND j.media_run_id=mid AND (
  j.status='UNKNOWN_OUTCOME' OR (j.status='RUNNING' AND j.stage IN ('IMAGE_GENERATE','IMAGE_UPLOAD','VIDEO_SUBMIT'))
  OR (j.stage='VIDEO_SUBMIT' AND j.status='SUCCEEDED' AND NOT EXISTS(
   SELECT 1 FROM public.generated_visual_jobs poll WHERE poll.tenant_id=j.tenant_id AND poll.generated_visual_run_id=j.generated_visual_run_id
   AND poll.block_id=j.block_id AND poll.stage='VIDEO_POLL' AND poll.status='SUCCEEDED'
   AND poll.result->>'request_id'=j.result->>'request_id' AND poll.result->>'status' IN ('COMPLETED','FAILED','BLOCKED','CANCELED'))))) $$;
-- Preserve 0028's original entitlement and duration checks. A parent failure can
-- release its quota only when its generated child has no unresolved provider work.
CREATE OR REPLACE FUNCTION private.billing_media_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
DECLARE r public.media_runs; uid uuid; cap int; measured numeric;
BEGIN
 IF TG_TABLE_NAME='media_jobs' THEN
  SELECT * INTO r FROM public.media_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.media_run_id;
  IF NEW.stage IN ('AVATAR_POLL','COMPOSE') THEN
   IF NOT EXISTS(SELECT 1 FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND stage='AVATAR_SUBMIT' AND status='SUCCEEDED') THEN
    RAISE EXCEPTION 'An authorized successful avatar submission is required' USING ERRCODE='23514'; END IF;
   SELECT id INTO uid FROM private.billing_usage WHERE tenant_id=r.tenant_id AND kind='VIDEO' AND operation_id=r.id AND status='RESERVED';
   IF EXISTS(SELECT 1 FROM private.billing_tenants WHERE tenant_id=r.tenant_id) AND uid IS NULL THEN
    RAISE EXCEPTION 'Existing video reservation required for free completion' USING ERRCODE='23514'; END IF;
  ELSE
   IF public.video_allowance(r.influencer_id,r.id)->'can_generate' IS DISTINCT FROM 'true'::jsonb THEN
    RAISE EXCEPTION 'An available live video allowance is required before provider execution' USING ERRCODE='23514'; END IF;
   uid:=private.billing_reserve(r.tenant_id,r.influencer_id,'VIDEO',r.id);
  END IF;
  IF NEW.stage='SPEECH' THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE id=uid;
   IF cap IS NOT NULL AND length(r.script->>'text')>cap*10 THEN
    RAISE EXCEPTION 'Script exceeds plan video allowance; shorten narration' USING ERRCODE='23514'; END IF;
  ELSIF NEW.stage IN ('AVATAR_SUBMIT','COMPOSE') THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE tenant_id=r.tenant_id AND kind='VIDEO' AND operation_id=r.id;
   SELECT (result->>'duration_seconds')::numeric INTO measured FROM public.media_jobs
    WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND stage='SPEECH' AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1;
   IF cap IS NOT NULL AND (measured IS NULL OR measured>cap) THEN
    RAISE EXCEPTION 'Measured video duration exceeds plan allowance' USING ERRCODE='23514'; END IF;
  END IF;
 ELSE
  IF NEW.status IN ('AWAITING_APPROVAL','APPROVED') THEN
   SELECT duration_limit INTO cap FROM private.billing_usage WHERE tenant_id=NEW.tenant_id AND kind='VIDEO' AND operation_id=NEW.id;
   IF cap IS NOT NULL AND (NEW.manifest->>'duration_seconds')::numeric>cap THEN
    RAISE EXCEPTION 'Final measured video exceeds plan allowance' USING ERRCODE='23514'; END IF;
   PERFORM private.billing_finish(NEW.tenant_id,'VIDEO',NEW.id,'SETTLED');
  ELSIF NEW.status IN ('FAILED','BLOCKED','UNKNOWN_OUTCOME') THEN
   PERFORM private.billing_finish(NEW.tenant_id,'VIDEO',NEW.id,
    CASE WHEN NEW.status='UNKNOWN_OUTCOME' OR private.generated_visual_uncertain(NEW.tenant_id,NEW.id)
     OR EXISTS(SELECT 1 FROM public.media_jobs j WHERE j.tenant_id=NEW.tenant_id AND j.media_run_id=NEW.id
      AND (j.status='UNKNOWN_OUTCOME' OR (j.stage='SPEECH' AND j.status='RUNNING'))) OR (
     EXISTS(SELECT 1 FROM public.media_jobs j WHERE j.tenant_id=NEW.tenant_id AND j.media_run_id=NEW.id
      AND j.stage='AVATAR_SUBMIT' AND j.status IN ('RUNNING','SUCCEEDED'))
     AND NOT EXISTS(SELECT 1 FROM public.media_jobs poll JOIN public.media_jobs submitted
      ON submitted.tenant_id=poll.tenant_id AND submitted.media_run_id=poll.media_run_id AND submitted.stage='AVATAR_SUBMIT' AND submitted.status='SUCCEEDED'
      WHERE poll.tenant_id=NEW.tenant_id AND poll.media_run_id=NEW.id AND poll.stage='AVATAR_POLL' AND poll.status='SUCCEEDED'
      AND poll.result->>'request_id'=submitted.result->>'request_id' AND poll.result->>'status' IN ('FAILED','BLOCKED','CANCELED'))
    ) THEN 'UNKNOWN_OUTCOME' ELSE 'RELEASED' END);
  END IF;
 END IF;
 RETURN NEW;
END $$;

REVOKE ALL ON FUNCTION private.guard_generated_visual_history(),private.guard_combined_media_spend(),private.billing_generated_visual_guard(),private.generated_visual_uncertain(uuid,uuid),
 private.check_media_current_0033(public.media_runs),private.check_generated_visual_current(public.generated_visual_runs),
 private.check_generated_visual_approved(public.generated_visual_runs),private.check_media_current(public.media_runs),
 private.bind_generated_visual_composition(),private.generated_visual_success(uuid,text,text),private.validate_generated_visual_usage(jsonb,text),
 private.generated_visual_url(jsonb,text) FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION public.create_generated_visual_profile(uuid,uuid,jsonb),public.start_generated_visual_run(uuid,uuid,jsonb,text,text),
 public.reserve_generated_visual_job(uuid,text,text,jsonb),public.finish_generated_visual_job(uuid,jsonb),
 public.fail_generated_visual_job(uuid,text,boolean,boolean,int,text,jsonb),public.review_generated_visual_run(uuid,text,text,text,jsonb,text),
 public.generated_visual_current(uuid),public.check_generated_visual_access(uuid,text,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.create_generated_visual_profile(uuid,uuid,jsonb),public.start_generated_visual_run(uuid,uuid,jsonb,text,text),
 public.reserve_generated_visual_job(uuid,text,text,jsonb),public.finish_generated_visual_job(uuid,jsonb),
 public.fail_generated_visual_job(uuid,text,boolean,boolean,int,text,jsonb),public.review_generated_visual_run(uuid,text,text,text,jsonb,text),
 public.generated_visual_current(uuid),public.check_generated_visual_access(uuid,text,boolean) TO mediaos_runtime;
