-- Agent supervision is a bounded coordinator, never an approval or trust authority.
CREATE TABLE organization_skills (
 skill_id text NOT NULL, version text NOT NULL, agent text NOT NULL,
 responsibility text NOT NULL, outcome text NOT NULL, validator text NOT NULL,
 allowed_actions jsonb NOT NULL, kpis jsonb NOT NULL, execution text NOT NULL,
 PRIMARY KEY(skill_id,version), CHECK(execution IN ('DETERMINISTIC','GUARDED_WORKFLOW','DEPENDENCY_REQUIRED'))
);
INSERT INTO organization_skills VALUES
 ('supervisor.plan','1','CEO / supervisor','Select bounded work and surface dependencies','A persisted research cycle or a specific next action','Tenant, profile and source policy guards','["QUEUE_RESEARCH","RESUME_CHECKPOINT","REQUEST_INPUT"]','["completed_cycles","cycle_latency_ms","needs_input_cycles"]','DETERMINISTIC'),
 ('research.discover','1','Researcher','Discover and capture official material through configured connectors','Immutable source snapshots linked to a research cycle','Trusted ingestion identity and source transport policy','["DISCOVER_CONFIGURED_SOURCE","CAPTURE_SOURCE"]','["documents_fetched","ingestion_failures","ingestion_retries"]','DETERMINISTIC'),
 ('editor.select','1','Editor','Evaluate source-backed opportunities for the configured audience','Version-pinned story proposals with reasons','Deterministic evidence validator','["SCORE_OPPORTUNITY","PROPOSE_STORY","REQUEST_INPUT"]','["proposals","verified_proposals"]','DETERMINISTIC'),
 ('validator.evidence','1','Independent validator','Reject stale, missing, fixture or conflicting evidence','Verified proposal or explicit block; not content approval','Database source, fact, date and lineage checks','["VALIDATE_EVIDENCE","BLOCK_PROPOSAL"]','["blocked_proposals","evidence_pass_rate"]','DETERMINISTIC'),
 ('content.carousel','1','Writer','Build a brief and carousel using only allowed evidence','Persisted content revision and QA report','Existing content QA and human approval guards','["BUILD_BRIEF","GENERATE_CAROUSEL","REQUEST_REVISION"]','["drafts_created","awaiting_approval"]','GUARDED_WORKFLOW'),
 ('design.render','1','Designer','Render exact approved content with platform constraints','A checked render package requiring visual review','Visual QA and exact manifest approval','["RENDER_CAROUSEL","CHECK_LAYOUT"]','["render_pass_rate"]','GUARDED_WORKFLOW'),
 ('publisher.dispatch','1','Publisher','Dispatch only an explicitly authorized exact post','Platform receipt or explicit unknown outcome','Content, visual, account and dispatch guards','["PREFLIGHT_EXACT_POST","DISPATCH_AUTHORIZED_POST","RECONCILE"]','["verified_posts","unknown_outcomes"]','DEPENDENCY_REQUIRED'),
 ('analyst.observe','1','Analyst','Measure actual platform responses without inventing outcomes','Dated attributed observations; unavailable values stay unknown','Verified platform receipt and metric definition checks','["COLLECT_AUTHORIZED_INSIGHTS","COMPARE_OBSERVATIONS"]','["verified_observations","engagement_rate"]','DEPENDENCY_REQUIRED');
ALTER TABLE organization_skills ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_skills FORCE ROW LEVEL SECURITY;
CREATE POLICY authenticated_catalog ON organization_skills USING(context_tenant() IS NOT NULL);
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON organization_skills FOR EACH ROW EXECUTE FUNCTION immutable_record();
GRANT SELECT ON organization_skills TO mediaos_runtime;

-- Coverage is maintenance-owned configuration, not a branch in the orchestration code.
CREATE TABLE organization_source_coverage (
 category_id text NOT NULL REFERENCES studio_categories, connector text NOT NULL,
 country text NOT NULL, PRIMARY KEY(category_id,connector,country)
);
INSERT INTO organization_source_coverage VALUES ('business','BDNS','ES'),('business','BOE','ES');
ALTER TABLE organization_source_coverage ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_source_coverage FORCE ROW LEVEL SECURITY;
CREATE POLICY authenticated_catalog ON organization_source_coverage USING(context_tenant() IS NOT NULL);
GRANT SELECT ON organization_source_coverage TO mediaos_runtime;

CREATE TABLE organization_profiles (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, mission_id uuid NOT NULL, version int NOT NULL CHECK(version>0),
 schema_version int NOT NULL DEFAULT 1 CHECK(schema_version=1), payload jsonb NOT NULL,
 content_hash text NOT NULL CHECK(content_hash=private.visual_hash(payload)),
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,id,influencer_id), UNIQUE(tenant_id,influencer_id,version),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,mission_id,influencer_id) REFERENCES missions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE organization_cycles (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, profile_id uuid NOT NULL, mission_id uuid NOT NULL,
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 input_hash text NOT NULL, request jsonb NOT NULL, correlation_id uuid NOT NULL, created_by uuid NOT NULL,
 state text NOT NULL DEFAULT 'QUEUED' CHECK(state IN ('QUEUED','RUNNING','COMPLETED','NEEDS_INPUT','RETRY_WAIT','FAILED')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 started_at timestamptz, ended_at timestamptz, retry_at timestamptz, error_category text,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,idempotency_key),
 FOREIGN KEY(tenant_id,profile_id,influencer_id) REFERENCES organization_profiles(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,mission_id,influencer_id) REFERENCES missions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE organization_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 cycle_id uuid NOT NULL, step_key text NOT NULL CHECK(length(step_key) BETWEEN 1 AND 150),
 skill_id text NOT NULL, skill_version text NOT NULL DEFAULT '1', attempt int NOT NULL CHECK(attempt BETWEEN 1 AND 3),
 input_hash text NOT NULL, input_schema_version int NOT NULL DEFAULT 1 CHECK(input_schema_version=1),
 output_schema_version int NOT NULL DEFAULT 1 CHECK(output_schema_version=1),
 provider text NOT NULL DEFAULT 'deterministic' CHECK(provider='deterministic'),
 model text, prompt_version text, tokens int NOT NULL DEFAULT 0 CHECK(tokens=0),
 cost numeric NOT NULL DEFAULT 0 CHECK(cost=0), started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,cycle_id,step_key,attempt),
 FOREIGN KEY(tenant_id,cycle_id) REFERENCES organization_cycles(tenant_id,id),
 FOREIGN KEY(skill_id,skill_version) REFERENCES organization_skills(skill_id,version)
);
CREATE TABLE organization_attempt_results (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 attempt_id uuid NOT NULL, status text NOT NULL CHECK(status IN ('SUCCEEDED','FAILED','INTERRUPTED')),
 output jsonb NOT NULL DEFAULT '{}', ended_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 latency_ms numeric NOT NULL CHECK(latency_ms>=0), error_category text,
 retryable boolean NOT NULL DEFAULT false, retry_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,attempt_id),
 FOREIGN KEY(tenant_id,attempt_id) REFERENCES organization_attempts(tenant_id,id)
);
CREATE TABLE organization_ingestions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 cycle_id uuid NOT NULL, ingestion_id uuid NOT NULL,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,cycle_id,ingestion_id),
 FOREIGN KEY(tenant_id,cycle_id) REFERENCES organization_cycles(tenant_id,id),
 FOREIGN KEY(tenant_id,ingestion_id) REFERENCES ingestion_runs(tenant_id,id)
);
CREATE TABLE organization_proposals (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 cycle_id uuid NOT NULL, proposal_key text NOT NULL, category_id text NOT NULL REFERENCES studio_categories,
 opportunity_version_id uuid, editorial_decision_id uuid, audience_segment_id uuid,
 status text NOT NULL CHECK(status IN ('VERIFIED','BLOCKED','NEEDS_INPUT','WATCH','IGNORE')),
 schema_version int NOT NULL DEFAULT 1 CHECK(schema_version=1), payload jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), expires_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,cycle_id,proposal_key),
 FOREIGN KEY(tenant_id,cycle_id) REFERENCES organization_cycles(tenant_id,id),
 FOREIGN KEY(tenant_id,opportunity_version_id) REFERENCES opportunity_versions(tenant_id,id),
 FOREIGN KEY(tenant_id,editorial_decision_id) REFERENCES editorial_decisions(tenant_id,id),
 FOREIGN KEY(tenant_id,audience_segment_id) REFERENCES audience_segments(tenant_id,id)
);
CREATE TABLE organization_proposal_workflows (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 proposal_id uuid NOT NULL, workflow_run_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,proposal_id), UNIQUE(tenant_id,workflow_run_id),
 FOREIGN KEY(tenant_id,proposal_id) REFERENCES organization_proposals(tenant_id,id),
 FOREIGN KEY(tenant_id,workflow_run_id) REFERENCES workflow_runs(tenant_id,id)
);
CREATE TABLE organization_audit (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 cycle_id uuid NOT NULL, actor_id uuid NOT NULL, event text NOT NULL, details jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), FOREIGN KEY(tenant_id,cycle_id) REFERENCES organization_cycles(tenant_id,id),
 FOREIGN KEY(tenant_id,actor_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE TABLE organization_policy_adoptions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, source_policy_id uuid NOT NULL, target_policy_id uuid NOT NULL,
 profile_id uuid NOT NULL, created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,influencer_id,source_policy_id,target_policy_id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,source_policy_id) REFERENCES mission_editorial_policies(tenant_id,id),
 FOREIGN KEY(tenant_id,target_policy_id) REFERENCES mission_editorial_policies(tenant_id,id),
 FOREIGN KEY(tenant_id,profile_id,influencer_id) REFERENCES organization_profiles(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE INDEX organization_cycles_queue ON organization_cycles(tenant_id,state,retry_at,created_at);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['organization_profiles','organization_cycles','organization_attempts',
 'organization_attempt_results','organization_ingestions','organization_proposals','organization_proposal_workflows','organization_audit','organization_policy_adoptions'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=context_tenant()) WITH CHECK(tenant_id=context_tenant())',t);
 EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
 IF t<>'organization_cycles' THEN
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_record()',t);
 END IF;
 END LOOP;
END $$;

CREATE FUNCTION public.organization_profile(iid uuid, mid uuid, expected int, data jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); previous public.organization_profiles; result uuid; item jsonb; k text;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||tenant::text||':'||iid::text,0));
 IF NOT EXISTS(SELECT 1 FROM public.missions WHERE tenant_id=tenant AND id=mid AND influencer_id=iid) THEN
 RAISE EXCEPTION 'Influencer mission not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO previous FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 IF coalesce(previous.version,0)<>expected THEN RAISE EXCEPTION 'Profile revision conflict' USING ERRCODE='23505'; END IF;
 IF data IS NULL OR jsonb_typeof(data)<>'object' OR data->>'schema_version' IS DISTINCT FROM '1'
 OR NOT(data ?& ARRAY['category_ids','audience_segment_ids','geography','topics'])
 OR data-ARRAY['schema_version','category_ids','audience_segment_ids','geography','topics']<>'{}'::jsonb THEN
 RAISE EXCEPTION 'Invalid editorial profile' USING ERRCODE='23514'; END IF;
 FOREACH k IN ARRAY ARRAY['category_ids','audience_segment_ids','geography','topics'] LOOP
 IF jsonb_typeof(data->k)<>'array' OR jsonb_array_length(data->k)>20 THEN RAISE EXCEPTION 'Invalid profile choices' USING ERRCODE='23514'; END IF;
 IF (SELECT count(DISTINCT value) FROM jsonb_array_elements(data->k))<>jsonb_array_length(data->k) THEN RAISE EXCEPTION 'Duplicate profile choices' USING ERRCODE='23514'; END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(data->k) LOOP
 IF jsonb_typeof(item)<>'string' OR length(item#>>'{}') NOT BETWEEN 1 AND 150 OR item#>>'{}'<>btrim(item#>>'{}') OR item#>>'{}' ~ '[[:cntrl:]]' THEN
 RAISE EXCEPTION 'Invalid profile text' USING ERRCODE='23514'; END IF;
 IF k='category_ids' AND NOT EXISTS(SELECT 1 FROM public.studio_categories WHERE id=item#>>'{}' AND enabled) THEN RAISE EXCEPTION 'Unknown category' USING ERRCODE='23514'; END IF;
 IF k='audience_segment_ids' AND NOT EXISTS(SELECT 1 FROM public.audience_segments WHERE tenant_id=tenant AND id=(item#>>'{}')::uuid) THEN RAISE EXCEPTION 'Unknown audience' USING ERRCODE='23514'; END IF;
 END LOOP; END LOOP;
 IF jsonb_array_length(data->'category_ids') NOT BETWEEN 1 AND 8 OR jsonb_array_length(data->'geography')>10 OR jsonb_array_length(data->'topics')>10 THEN
 RAISE EXCEPTION 'Invalid profile size' USING ERRCODE='23514'; END IF;
 IF previous.payload=data AND previous.mission_id=mid THEN RETURN previous.id; END IF;
 INSERT INTO public.organization_profiles(tenant_id,influencer_id,mission_id,version,payload,content_hash,created_by)
 VALUES(tenant,iid,mid,expected+1,data,private.visual_hash(data),public.context_principal()) RETURNING id INTO result;
 RETURN result; END $$;

CREATE FUNCTION public.organization_adopt_policy(iid uuid, template_mid uuid, template_pid uuid, expected int) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; source public.mission_editorial_policies;
 target public.mission_editorial_policies; countries jsonb; audiences jsonb; data jsonb; pid uuid; result uuid;
 BEGIN
 IF NOT public.has_role('ADMIN') THEN RAISE EXCEPTION 'Administrator required' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||tenant::text||':'||iid::text,0));
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 SELECT * INTO source FROM public.mission_editorial_policies WHERE tenant_id=tenant AND mission_id=template_mid ORDER BY version DESC LIMIT 1;
 IF p.id IS NULL OR p.version<>expected OR source.id IS DISTINCT FROM template_pid OR template_mid=p.mission_id THEN
 RAISE EXCEPTION 'Current owned profile and exact workspace policy required' USING ERRCODE='23514'; END IF;
 SELECT coalesce(jsonb_agg(country ORDER BY country),'[]'::jsonb) INTO countries FROM (
 SELECT DISTINCT s.country FROM public.source_definitions s JOIN public.organization_source_coverage c ON c.connector=s.connector AND c.country=s.country
 WHERE s.tenant_id=tenant AND s.enabled AND s.access_policy='PUBLIC_API' AND p.payload->'category_ids' ? c.category_id) covered;
 IF jsonb_array_length(countries)=0 THEN RAISE EXCEPTION 'No supported source coverage for these categories' USING ERRCODE='23514'; END IF;
 data:=p.payload;
 IF jsonb_array_length(data->'geography')=0 THEN data:=jsonb_set(data,'{geography}',countries); END IF;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements_text(data->'geography') g WHERE NOT(countries ? g)) THEN
 RAISE EXCEPTION 'Geography is outside reviewed source coverage' USING ERRCODE='23514'; END IF;
 IF jsonb_array_length(data->'audience_segment_ids')=0 THEN
 SELECT coalesce(jsonb_agg(a.id::text ORDER BY a.id),'[]'::jsonb) INTO audiences FROM public.audience_segments a
 WHERE a.tenant_id=tenant AND data->'geography' ? (a.payload->>'country');
 data:=jsonb_set(data,'{audience_segment_ids}',audiences); END IF;
 IF jsonb_array_length(data->'audience_segment_ids')=0 OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(data->'audience_segment_ids') aid
 LEFT JOIN public.audience_segments a ON a.tenant_id=tenant AND a.id::text=aid
 WHERE a.id IS NULL OR NOT(data->'geography' ? (a.payload->>'country'))) THEN
 RAISE EXCEPTION 'Compatible audience segments required' USING ERRCODE='23514'; END IF;
 pid:=public.organization_profile(iid,p.mission_id,p.version,data);
 SELECT * INTO target FROM public.mission_editorial_policies WHERE tenant_id=tenant AND mission_id=p.mission_id ORDER BY version DESC LIMIT 1;
 IF target.id IS NOT NULL AND target.payload=source.payload THEN result:=target.id;
 ELSE
 INSERT INTO public.mission_editorial_policies(tenant_id,mission_id,version,schema_version,payload)
 VALUES(tenant,p.mission_id,coalesce(target.version,0)+1,source.schema_version,source.payload) RETURNING id INTO result;
 END IF;
 INSERT INTO public.organization_policy_adoptions(tenant_id,influencer_id,source_policy_id,target_policy_id,profile_id,created_by)
 VALUES(tenant,iid,source.id,result,pid,public.context_principal()) ON CONFLICT DO NOTHING;
 RETURN result; END $$;

CREATE FUNCTION public.organization_create_cycle(pid uuid, request_key text, data jsonb, correlation uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; old public.organization_cycles; result uuid;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL
 OR data IS NULL OR jsonb_typeof(data)<>'object' OR NOT(data ?& ARRAY['influencer_id','topic','lookback_days','max_stories'])
 OR data-ARRAY['influencer_id','topic','lookback_days','max_stories']<>'{}'::jsonb
 OR length(data->>'topic')>150 OR (data->>'lookback_days')::int NOT BETWEEN 1 AND 31 OR (data->>'max_stories')::int NOT BETWEEN 1 AND 10 THEN
 RAISE EXCEPTION 'Invalid research request' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-create:'||tenant::text||':'||request_key,0));
 SELECT * INTO old FROM public.organization_cycles WHERE tenant_id=tenant AND idempotency_key=request_key;
 IF old.id IS NOT NULL THEN
 IF old.input_hash<>private.visual_hash(data) THEN RAISE EXCEPTION 'Research idempotency conflict' USING ERRCODE='23505'; END IF;
 RETURN old.id; END IF;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND id=pid AND influencer_id=(data->>'influencer_id')::uuid;
 IF p.id IS NULL OR EXISTS(SELECT 1 FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=p.influencer_id AND version>p.version) THEN
 RAISE EXCEPTION 'Current profile required' USING ERRCODE='23514'; END IF;
 INSERT INTO public.organization_cycles(tenant_id,influencer_id,profile_id,mission_id,idempotency_key,input_hash,request,correlation_id,created_by)
 VALUES(tenant,p.influencer_id,p.id,p.mission_id,request_key,private.visual_hash(data),data,correlation,public.context_principal()) RETURNING id INTO result;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event) VALUES(tenant,result,public.context_principal(),'QUEUED');
 RETURN result; END $$;

CREATE FUNCTION public.organization_transition(cid uuid, target text, category text DEFAULT NULL) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); r public.organization_cycles; delay_at timestamptz;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.organization_cycles WHERE tenant_id=tenant AND id=cid FOR UPDATE;
 IF r.id IS NULL THEN RAISE EXCEPTION 'Cycle not found' USING ERRCODE='P0002'; END IF;
 IF r.state=target THEN RETURN; END IF;
 IF NOT ((r.state IN ('QUEUED','RETRY_WAIT') AND target='RUNNING') OR (r.state='RUNNING' AND target IN ('COMPLETED','NEEDS_INPUT','RETRY_WAIT','FAILED'))) THEN
 RAISE EXCEPTION 'Invalid organization transition' USING ERRCODE='23514'; END IF;
 IF target='RUNNING' AND r.retry_at>clock_timestamp() THEN RAISE EXCEPTION 'Research backoff active' USING ERRCODE='23514'; END IF;
 IF target IN ('COMPLETED','NEEDS_INPUT') AND NOT EXISTS(SELECT 1 FROM public.organization_proposals WHERE tenant_id=tenant AND cycle_id=cid) THEN
 RAISE EXCEPTION 'A cycle must persist an outcome' USING ERRCODE='23514'; END IF;
 IF target='COMPLETED' AND EXISTS(SELECT 1 FROM unnest(ARRAY['supervisor.plan','editor.select','validator.evidence']) skill
 WHERE NOT EXISTS(SELECT 1 FROM public.organization_attempts a JOIN public.organization_attempt_results x ON x.tenant_id=a.tenant_id AND x.attempt_id=a.id
 WHERE a.tenant_id=tenant AND a.cycle_id=cid AND a.skill_id=skill AND x.status='SUCCEEDED')) THEN
 RAISE EXCEPTION 'Required agent checkpoints are incomplete' USING ERRCODE='23514'; END IF;
 IF target='RETRY_WAIT' THEN
 SELECT max(x.retry_at) INTO delay_at FROM public.organization_attempt_results x JOIN public.organization_attempts a ON a.tenant_id=x.tenant_id AND a.id=x.attempt_id
 WHERE a.tenant_id=tenant AND a.cycle_id=cid AND x.retryable;
 IF delay_at IS NULL THEN RAISE EXCEPTION 'Persisted retry required' USING ERRCODE='23514'; END IF; END IF;
 UPDATE public.organization_cycles SET state=target,updated_at=clock_timestamp(),error_category=category,
 started_at=coalesce(started_at,CASE WHEN target='RUNNING' THEN clock_timestamp() END),
 ended_at=CASE WHEN target IN ('COMPLETED','NEEDS_INPUT','FAILED') THEN clock_timestamp() END,retry_at=delay_at WHERE id=cid;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event,details)
 VALUES(tenant,cid,public.context_principal(),target,jsonb_build_object('from',r.state,'error_category',category));
 END $$;

CREATE FUNCTION public.organization_attempt(cid uuid, step text, skill text, digest text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); r public.organization_cycles; previous public.organization_attempts; outcome public.organization_attempt_results; result uuid;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.organization_cycles WHERE tenant_id=tenant AND id=cid FOR UPDATE;
 IF r.id IS NULL OR r.state<>'RUNNING' OR skill NOT IN ('supervisor.plan','research.discover','editor.select','validator.evidence') OR digest !~ '^[0-9a-f]{64}$' THEN
 RAISE EXCEPTION 'Invalid attempt stage' USING ERRCODE='23514'; END IF;
 SELECT * INTO previous FROM public.organization_attempts WHERE tenant_id=tenant AND cycle_id=cid AND step_key=step ORDER BY attempt DESC LIMIT 1;
 IF previous.id IS NOT NULL THEN
 SELECT * INTO outcome FROM public.organization_attempt_results WHERE tenant_id=tenant AND attempt_id=previous.id;
 IF previous.skill_id<>skill OR previous.input_hash<>digest THEN RAISE EXCEPTION 'Attempt input changed' USING ERRCODE='23514'; END IF;
 IF outcome.status='SUCCEEDED' THEN RETURN previous.id; END IF;
 IF outcome.retry_at>clock_timestamp() OR (outcome.id IS NOT NULL AND NOT outcome.retryable) OR previous.attempt>=3 THEN RAISE EXCEPTION 'Attempt cannot retry' USING ERRCODE='23514'; END IF;
 IF outcome.id IS NULL THEN
 INSERT INTO public.organization_attempt_results(tenant_id,attempt_id,status,latency_ms,error_category,retryable)
 VALUES(tenant,previous.id,'INTERRUPTED',extract(epoch FROM clock_timestamp()-previous.started_at)*1000,'PROCESS_INTERRUPTED',true); END IF;
 END IF;
 INSERT INTO public.organization_attempts(tenant_id,cycle_id,step_key,skill_id,attempt,input_hash)
 VALUES(tenant,cid,step,skill,coalesce(previous.attempt,0)+1,digest) RETURNING id INTO result;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event,details)
 VALUES(tenant,cid,public.context_principal(),'ATTEMPT_STARTED',jsonb_build_object('attempt_id',result,'skill_id',skill));
 RETURN result; END $$;

CREATE FUNCTION public.organization_finish_attempt(aid uuid, outcome text, data jsonb, category text DEFAULT NULL, retry boolean DEFAULT false) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); a public.organization_attempts;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO a FROM public.organization_attempts WHERE tenant_id=tenant AND id=aid;
 IF a.id IS NULL OR outcome NOT IN ('SUCCEEDED','FAILED') OR data IS NULL OR jsonb_typeof(data)<>'object' OR octet_length(data::text)>100000 THEN RAISE EXCEPTION 'Invalid attempt outcome' USING ERRCODE='23514'; END IF;
 -- Recorded output is diagnostic only: no supplied PASS/claim can change evidence or approve content.
 INSERT INTO public.organization_attempt_results(tenant_id,attempt_id,status,output,latency_ms,error_category,retryable,retry_at)
 VALUES(tenant,aid,outcome,data,extract(epoch FROM clock_timestamp()-a.started_at)*1000,category,
 outcome='FAILED' AND retry AND a.attempt<3,
 CASE WHEN outcome='FAILED' AND retry AND a.attempt<3 THEN greatest(clock_timestamp()+make_interval(secs=>power(2,a.attempt)::int*15),
 (SELECT max(i.retry_at) FROM public.organization_ingestions oi JOIN public.ingestion_runs i ON i.tenant_id=oi.tenant_id AND i.id=oi.ingestion_id
 WHERE oi.tenant_id=tenant AND oi.cycle_id=a.cycle_id)) END)
 ON CONFLICT(tenant_id,attempt_id) DO NOTHING;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event,details)
 VALUES(tenant,a.cycle_id,public.context_principal(),'ATTEMPT_FINISHED',jsonb_build_object('attempt_id',aid,'status',outcome));
 END $$;

CREATE FUNCTION public.organization_link_ingestion(cid uuid, iid uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); r public.organization_cycles; i public.ingestion_runs; p public.organization_profiles;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.organization_cycles WHERE tenant_id=tenant AND id=cid;
 SELECT * INTO i FROM public.ingestion_runs WHERE tenant_id=tenant AND id=iid;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND id=r.profile_id;
 IF r.id IS NULL OR r.state<>'RUNNING' OR i.id IS NULL OR NOT EXISTS(SELECT 1 FROM public.source_definitions s JOIN public.organization_source_coverage c ON c.connector=s.connector AND c.country=s.country
 WHERE s.tenant_id=tenant AND s.id=i.source_definition_id AND p.payload->'category_ids' ? c.category_id AND s.enabled AND s.access_policy='PUBLIC_API') THEN
 RAISE EXCEPTION 'Ingestion coverage mismatch' USING ERRCODE='23514'; END IF;
 INSERT INTO public.organization_ingestions(tenant_id,cycle_id,ingestion_id) VALUES(tenant,cid,iid) ON CONFLICT DO NOTHING;
 END $$;

CREATE FUNCTION public.organization_need_input(cid uuid, cat text, reason text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); r public.organization_cycles; p public.organization_profiles; result uuid;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.organization_cycles WHERE tenant_id=tenant AND id=cid;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND id=r.profile_id;
 IF r.id IS NULL OR r.state<>'RUNNING' OR NOT(p.payload->'category_ids' ? cat) OR reason NOT IN ('SOURCE_COVERAGE','MISSION_POLICY','AUDIENCE','NO_MATCH','INGESTION_IDENTITY','PROFILE_CHANGED','GEOGRAPHY') THEN
 RAISE EXCEPTION 'Invalid input request' USING ERRCODE='23514'; END IF;
 SELECT id INTO result FROM public.organization_proposals WHERE tenant_id=tenant AND cycle_id=cid AND proposal_key='input:'||cat||':'||reason;
 IF result IS NOT NULL THEN RETURN result; END IF;
 INSERT INTO public.organization_proposals(tenant_id,cycle_id,proposal_key,category_id,status,payload)
 VALUES(tenant,cid,'input:'||cat||':'||reason,cat,'NEEDS_INPUT',jsonb_build_object('schema_version',1,'title','Choose the next story direction',
 'reasons',jsonb_build_array(reason),'next_action','ADD_TRUSTED_SOURCE','source_urls','[]'::jsonb,'score',NULL,'verification','NEEDS_INPUT',
 'notice',CASE reason WHEN 'NO_MATCH' THEN 'No qualified story was found in this bounded search. Try a different topic or add your own trusted source.'
 WHEN 'SOURCE_COVERAGE' THEN 'Automatic research is not yet available for this category. Add a trusted source or choose a supported category.'
 WHEN 'PROFILE_CHANGED' THEN 'Your influencer preferences changed. Start a new search using the updated direction.'
 WHEN 'GEOGRAPHY' THEN 'The selected geography is not covered by these sources. Choose a covered geography or add a trusted source.'
 ELSE 'Research needs workspace configuration before it can continue. Add a trusted source while an administrator enables source coverage and audience policy.' END)) RETURNING id INTO result;
 RETURN result; END $$;

CREATE FUNCTION public.organization_propose(cid uuid, eid uuid, cat text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); r public.organization_cycles; p public.organization_profiles; e public.editorial_decisions;
 s public.relevance_scores; v public.opportunity_versions; o public.opportunities; result uuid; valid boolean; state text; urls jsonb;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.organization_cycles WHERE tenant_id=tenant AND id=cid FOR UPDATE;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND id=r.profile_id;
 SELECT * INTO e FROM public.editorial_decisions WHERE tenant_id=tenant AND id=eid;
 SELECT * INTO s FROM public.relevance_scores WHERE tenant_id=tenant AND id=e.relevance_score_id;
 SELECT * INTO v FROM public.opportunity_versions WHERE tenant_id=tenant AND id=s.opportunity_version_id;
 SELECT * INTO o FROM public.opportunities WHERE tenant_id=tenant AND id=v.opportunity_id FOR UPDATE;
 IF r.id IS NULL OR r.state<>'RUNNING' OR e.id IS NULL OR s.mission_id<>r.mission_id OR v.id IS NULL
 OR NOT(p.payload->'category_ids' ? cat) OR NOT(p.payload->'audience_segment_ids' ? s.audience_segment_id::text)
 OR NOT EXISTS(SELECT 1 FROM public.organization_ingestions oi JOIN public.source_observations ob ON ob.tenant_id=oi.tenant_id AND ob.ingestion_run_id=oi.ingestion_id
 JOIN public.source_snapshots ss ON ss.tenant_id=ob.tenant_id AND ss.raw_document_id=ob.raw_document_id
 JOIN public.source_definitions d ON d.tenant_id=ss.tenant_id AND d.id=ss.source_definition_id
 JOIN public.organization_source_coverage coverage ON coverage.connector=d.connector AND coverage.country=d.country AND coverage.category_id=cat
 WHERE oi.tenant_id=tenant AND oi.cycle_id=cid AND v.payload->'source_hashes' ? ss.id::text) THEN
 RAISE EXCEPTION 'Proposal lineage mismatch' USING ERRCODE='23514'; END IF;
 SELECT id INTO result FROM public.organization_proposals WHERE tenant_id=tenant AND cycle_id=cid AND proposal_key=v.id::text||':'||s.audience_segment_id::text;
 IF result IS NOT NULL THEN RETURN result; END IF;
 valid:=o.current_version_id=v.id AND s.expires_at>clock_timestamp() AND v.closing_date>=timezone('UTC',clock_timestamp())::date
 AND s.policy_id=(SELECT id FROM public.mission_editorial_policies WHERE tenant_id=tenant AND mission_id=r.mission_id ORDER BY version DESC LIMIT 1)
 AND clock_timestamp()<(SELECT min(coalesce((SELECT max(ob.fetched_at) FROM public.source_observations ob
 WHERE ob.tenant_id=ss.tenant_id AND ob.raw_document_id=ss.raw_document_id AND NOT ob.is_fixture),ss.captured_at))
 +make_interval(hours=>(policy.payload->>'freshness_hours')::int)
 FROM public.source_snapshots ss JOIN public.mission_editorial_policies policy ON policy.tenant_id=ss.tenant_id AND policy.id=s.policy_id
 WHERE ss.tenant_id=tenant AND v.payload->'source_hashes' ? ss.id::text GROUP BY policy.payload)
 AND (v.opening_date IS NULL OR v.opening_date<=v.closing_date)
 AND NOT EXISTS(SELECT 1 FROM public.verification_conflicts WHERE tenant_id=tenant AND opportunity_id=o.id)
 AND (SELECT count(*) FROM jsonb_object_keys(v.payload->'source_hashes'))>0
 AND NOT EXISTS(SELECT 1 FROM jsonb_object_keys(v.payload->'source_hashes') key LEFT JOIN public.source_snapshots ss ON ss.tenant_id=tenant AND ss.id::text=key
 WHERE ss.id IS NULL OR ss.is_fixture OR ss.verification_status<>'VERIFIED' OR ss.checksum IS DISTINCT FROM v.payload->'source_hashes'->>key)
 AND EXISTS(SELECT 1 FROM public.opportunity_facts f WHERE f.tenant_id=tenant AND f.opportunity_id=o.id AND f.verification_status='VERIFIED' AND v.payload->'source_hashes' ? f.source_snapshot_id::text)
 AND NOT EXISTS(SELECT 1 FROM public.opportunity_facts f JOIN public.source_snapshots ss ON ss.tenant_id=f.tenant_id AND ss.id=f.source_snapshot_id
 WHERE f.tenant_id=tenant AND f.opportunity_id=o.id AND v.payload->'source_hashes' ? f.source_snapshot_id::text
 AND (f.verification_status<>'VERIFIED' OR substring(ss.raw_content FROM f.span_start+1 FOR f.span_end-f.span_start)<>f.statement));
 state:=CASE WHEN NOT coalesce(valid,false) OR e.decision='HUMAN_REVIEW'
 OR (e.decision='CREATE_CONTENT' AND (s.payload->>'eligibility' IS DISTINCT FROM 'POTENTIALLY_ELIGIBLE' OR v.payload->'profile'->>'sme' IS DISTINCT FROM 'YES'))
 THEN 'BLOCKED' WHEN e.decision='CREATE_CONTENT' THEN 'VERIFIED' WHEN e.decision='WATCH' THEN 'WATCH' ELSE 'IGNORE' END;
 SELECT coalesce(jsonb_agg(ss.canonical_url ORDER BY ss.id),'[]'::jsonb) INTO urls FROM public.source_snapshots ss WHERE ss.tenant_id=tenant AND v.payload->'source_hashes' ? ss.id::text;
 INSERT INTO public.organization_proposals(tenant_id,cycle_id,proposal_key,category_id,opportunity_version_id,editorial_decision_id,audience_segment_id,status,expires_at,payload)
 VALUES(tenant,cid,v.id::text||':'||s.audience_segment_id::text,cat,v.id,e.id,s.audience_segment_id,state,s.expires_at,
 jsonb_build_object('schema_version',1,'title',v.title,'reasons',coalesce(e.payload->'reasons','[]'::jsonb)||CASE WHEN state='BLOCKED' THEN '["EVIDENCE_VALIDATION_BLOCKED"]'::jsonb ELSE '[]'::jsonb END,
 'next_action',CASE state WHEN 'VERIFIED' THEN 'CREATE_DRAFT' WHEN 'BLOCKED' THEN 'REVIEW_EVIDENCE' WHEN 'WATCH' THEN 'WAIT' ELSE 'SKIP' END,
 'source_urls',urls,'score',s.payload->'final_score','verification',CASE WHEN state IN ('VERIFIED','WATCH','IGNORE') THEN 'VERIFIED' ELSE 'BLOCKED' END,
 'notice','Deterministic source-backed selection. A relevance score is not a prediction of engagement or a content approval.')) RETURNING id INTO result;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event,details) VALUES(tenant,cid,public.context_principal(),'PROPOSAL_VALIDATED',jsonb_build_object('proposal_id',result,'status',state));
 RETURN result; END $$;

CREATE FUNCTION public.organization_bind_workflow(pid uuid, rid uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_proposals; c public.organization_cycles; r public.workflow_runs; b public.workflow_opportunities;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO p FROM public.organization_proposals WHERE tenant_id=tenant AND id=pid;
 SELECT * INTO c FROM public.organization_cycles WHERE tenant_id=tenant AND id=p.cycle_id;
 SELECT * INTO r FROM public.workflow_runs WHERE tenant_id=tenant AND id=rid;
 SELECT * INTO b FROM public.workflow_opportunities WHERE tenant_id=tenant AND workflow_run_id=rid;
 -- Existing links are immutable historical records and safe to replay. A first link must
 -- be written in the same transaction that creates the SOURCE_CAPTURED workflow.
 IF EXISTS(SELECT 1 FROM public.organization_proposal_workflows WHERE tenant_id=tenant AND proposal_id=pid AND workflow_run_id=rid) THEN RETURN; END IF;
 IF p.id IS NULL OR p.status<>'VERIFIED' OR r.id IS NULL OR r.influencer_id<>c.influencer_id OR r.mission_id<>c.mission_id OR b.opportunity_version_id IS DISTINCT FROM p.opportunity_version_id OR b.audience_segment_id IS DISTINCT FROM p.audience_segment_id THEN
 RAISE EXCEPTION 'Proposal workflow mismatch' USING ERRCODE='23514'; END IF;
 IF r.state<>'SOURCE_CAPTURED' OR r.idempotency_key<>'organization-proposal:'||pid::text OR p.expires_at<=clock_timestamp()
 OR b.editorial_decision_id<>p.editorial_decision_id
 OR c.profile_id IS DISTINCT FROM (SELECT id FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=c.influencer_id ORDER BY version DESC LIMIT 1)
 OR jsonb_array_length(public.intelligence_findings(rid))>0 THEN
 RAISE EXCEPTION 'Current exact proposal required before generation' USING ERRCODE='23514'; END IF;
 INSERT INTO public.organization_proposal_workflows(tenant_id,proposal_id,workflow_run_id) VALUES(tenant,pid,rid) ON CONFLICT(tenant_id,proposal_id) DO NOTHING;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event,details) VALUES(tenant,c.id,public.context_principal(),'WORKFLOW_LINKED',jsonb_build_object('proposal_id',pid,'workflow_run_id',rid));
 END $$;

REVOKE ALL ON FUNCTION public.organization_profile(uuid,uuid,int,jsonb),public.organization_create_cycle(uuid,text,jsonb,uuid),
 public.organization_adopt_policy(uuid,uuid,uuid,int),
 public.organization_transition(uuid,text,text),public.organization_attempt(uuid,text,text,text),public.organization_finish_attempt(uuid,text,jsonb,text,boolean),
 public.organization_link_ingestion(uuid,uuid),public.organization_need_input(uuid,text,text),public.organization_propose(uuid,uuid,text),public.organization_bind_workflow(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.organization_profile(uuid,uuid,int,jsonb),public.organization_create_cycle(uuid,text,jsonb,uuid),
 public.organization_adopt_policy(uuid,uuid,uuid,int),
 public.organization_transition(uuid,text,text),public.organization_attempt(uuid,text,text,text),public.organization_finish_attempt(uuid,text,jsonb,text,boolean),
 public.organization_link_ingestion(uuid,uuid),public.organization_need_input(uuid,text,text),public.organization_propose(uuid,uuid,text),public.organization_bind_workflow(uuid,uuid) TO mediaos_runtime;
