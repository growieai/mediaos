-- A model reservation is an explicit one-call authorization, never an approval.
CREATE TABLE video_model_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 video_plan_id uuid NOT NULL, workflow_run_id uuid NOT NULL, step_id uuid NOT NULL,
 skill_run_id uuid NOT NULL, policy_id uuid NOT NULL, attempt int NOT NULL DEFAULT 1 CHECK(attempt=1),
 context jsonb NOT NULL, context_hash text NOT NULL CHECK(context_hash=private.visual_hash(context)),
 request jsonb NOT NULL, request_hash text NOT NULL CHECK(request_hash=private.visual_hash(request)),
 reserved_input_tokens int NOT NULL CHECK(reserved_input_tokens>0), reserved_output_tokens int NOT NULL CHECK(reserved_output_tokens>0),
 expected_max_cost numeric NOT NULL CHECK(expected_max_cost>0),
 status text NOT NULL CHECK(status IN ('RUNNING','SUCCEEDED','FAILED','UNKNOWN_OUTCOME')),
 result jsonb, execution jsonb, error_category text CHECK(error_category IS NULL OR error_category ~ '^[A-Z][A-Z0-9_]{0,79}$'),
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,video_plan_id), UNIQUE(tenant_id,skill_run_id), UNIQUE(tenant_id,step_id),
 FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id) REFERENCES video_plans(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,step_id) REFERENCES video_plan_steps(tenant_id,id),
 FOREIGN KEY(tenant_id,skill_run_id,workflow_run_id) REFERENCES skill_runs(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,policy_id) REFERENCES text_ai_policies(tenant_id,id),
 CHECK((status='RUNNING')=(ended_at IS NULL)), CHECK((status='SUCCEEDED')=(result IS NOT NULL))
);
CREATE INDEX video_model_daily ON video_model_attempts(tenant_id,started_at);
ALTER TABLE video_model_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE video_model_attempts FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_boundary ON video_model_attempts USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant());
REVOKE ALL ON video_model_attempts FROM PUBLIC,mediaos_runtime;
GRANT SELECT ON video_model_attempts TO mediaos_runtime;
CREATE FUNCTION private.guard_video_model_history() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='DELETE' OR OLD.status<>'RUNNING' OR
  (to_jsonb(OLD)-ARRAY['status','result','execution','error_category','ended_at']) IS DISTINCT FROM
  (to_jsonb(NEW)-ARRAY['status','result','execution','error_category','ended_at']) THEN
  RAISE EXCEPTION 'Video model attempt history is immutable' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON video_model_attempts FOR EACH ROW EXECUTE FUNCTION private.guard_video_model_history();
ALTER TABLE video_plan_steps DROP CONSTRAINT video_plan_steps_status_check;
ALTER TABLE video_plan_steps ADD CONSTRAINT video_plan_steps_status_check CHECK(status IN ('RUNNING','SUCCEEDED','FAILED','UNKNOWN_OUTCOME'));

CREATE FUNCTION private.video_model_context(pid uuid) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans; w public.workflow_runs; rp public.research_pack_versions; b public.video_plan_steps; sources jsonb;
BEGIN
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 IF p.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=p.tenant_id AND id=p.workflow_run_id FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=w.tenant_id AND id=pid FOR UPDATE;
 PERFORM private.check_video_plan(p);
 SELECT * INTO rp FROM public.research_pack_versions WHERE tenant_id=w.tenant_id AND id=p.research_version_id;
 SELECT * INTO b FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage='BRIEF';
 IF p.status<>'CREATED' OR b.id IS NULL OR b.status<>'SUCCEEDED' THEN
  RAISE EXCEPTION 'Current completed video brief required' USING ERRCODE='23514'; END IF;
 PERFORM 1 FROM public.source_snapshots s JOIN public.research_pack_sources rs ON rs.tenant_id=s.tenant_id AND rs.source_snapshot_id=s.id
 WHERE rs.tenant_id=p.tenant_id AND rs.research_version_id=rp.id ORDER BY s.id FOR UPDATE OF s;
 SELECT jsonb_agg(jsonb_build_object('id',s.id,'checksum',s.checksum,'verification',s.verification_status,'fixture',s.is_fixture) ORDER BY s.id)
 INTO sources FROM public.source_snapshots s JOIN public.research_pack_sources rs ON rs.tenant_id=s.tenant_id AND rs.source_snapshot_id=s.id
 WHERE rs.tenant_id=p.tenant_id AND rs.research_version_id=rp.id;
 RETURN jsonb_build_object('video_plan_id',p.id,'plan_input_hash',p.input_hash,'asset_version_id',p.asset_version_id,
  'research_version_id',rp.id,'research_hash',rp.content_hash,'qa_report_id',p.qa_report_id,
  'influencer_version_id',w.influencer_version_id,'brief_hash',private.visual_hash(b.output),'sources',sources);
END $$;

CREATE FUNCTION public.reserve_video_model_attempt(pid uuid,policy uuid,p jsonb,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE plan public.video_plans; cfg public.text_ai_policies; ctx jsonb; result uuid; sid uuid; stepid uuid;
 input_bound int; output_bound int; expected numeric; consent_limit numeric; run_total numeric; day_total numeric; run_calls int; day_calls int;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 ctx:=private.video_model_context(pid);
 SELECT * INTO plan FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 IF plan.request->'allow_model_spend' IS DISTINCT FROM 'true'::jsonb OR plan.request->'proposal' IS DISTINCT FROM 'null'::jsonb
  OR inputhash IS DISTINCT FROM private.visual_hash(p) THEN
  RAISE EXCEPTION 'Explicit one-call video model authorization required' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.video_model_attempts WHERE tenant_id=plan.tenant_id AND video_plan_id=pid)
  OR EXISTS(SELECT 1 FROM public.video_plan_steps WHERE tenant_id=plan.tenant_id AND video_plan_id=pid AND stage='SCRIPT') THEN
  RAISE EXCEPTION 'Video writer attempt cannot be replayed or switch provider' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('text-ai-budget:'||plan.tenant_id::text,0));
 SELECT * INTO cfg FROM public.text_ai_policies WHERE tenant_id=plan.tenant_id ORDER BY version DESC LIMIT 1;
 IF cfg.id IS DISTINCT FROM policy OR NOT (cfg.payload->>'enabled')::boolean OR (cfg.payload->>'expires_at')::timestamptz<=clock_timestamp() THEN
  RAISE EXCEPTION 'Current enabled model policy required' USING ERRCODE='23514'; END IF;
 IF plan.request->>'model_policy_id' IS DISTINCT FROM cfg.id::text THEN
  RAISE EXCEPTION 'Displayed model policy changed; exact consent is required' USING ERRCODE='23514'; END IF;
 consent_limit:=private.media_decimal(plan.request,'model_policy_limit_usd',1000);
 IF consent_limit>(cfg.payload->>'per_run_usd')::numeric THEN
  RAISE EXCEPTION 'Model consent cannot exceed the displayed workflow policy limit' USING ERRCODE='23514'; END IF;
 IF NOT private.media_keys(p,ARRAY['model','store','max_output_tokens','input','text']) OR p->'store' IS DISTINCT FROM 'false'::jsonb
  OR p->>'model' IS DISTINCT FROM cfg.payload->>'model' OR p->'max_output_tokens' IS DISTINCT FROM cfg.payload->'max_output_tokens'
  OR octet_length(p::text)>(cfg.payload->>'max_input_bytes')::int OR p->'text'->'format'->'strict' IS DISTINCT FROM 'true'::jsonb
  OR p->'text'->'format'->>'type' IS DISTINCT FROM 'json_schema' OR p->'text'->'format'->>'name' IS DISTINCT FROM 'video_script_proposal'
  OR (p#>>'{input,1,content}')::jsonb->'brief' IS DISTINCT FROM (SELECT output FROM public.video_plan_steps WHERE tenant_id=plan.tenant_id AND video_plan_id=pid AND stage='BRIEF') THEN
  RAISE EXCEPTION 'Bounded exact structured video request required' USING ERRCODE='23514'; END IF;
 input_bound:=octet_length(p::text)+4096; output_bound:=(cfg.payload->>'max_output_tokens')::int;
 expected:=ceil(input_bound*(cfg.payload->>'input_usd_per_million_tokens')::numeric+output_bound*(cfg.payload->>'output_usd_per_million_tokens')::numeric)/1000000;
 IF expected>consent_limit THEN
  RAISE EXCEPTION 'Model reservation exceeds the explicitly acknowledged limit' USING ERRCODE='23514'; END IF;
 SELECT coalesce(sum(expected_max_cost),0),count(*) INTO run_total,run_calls FROM (
  SELECT expected_max_cost FROM public.text_ai_attempts WHERE tenant_id=plan.tenant_id AND workflow_run_id=plan.workflow_run_id
  UNION ALL SELECT expected_max_cost FROM public.video_model_attempts WHERE tenant_id=plan.tenant_id AND workflow_run_id=plan.workflow_run_id) attempts;
 SELECT coalesce(sum(expected_max_cost),0),count(*) INTO day_total,day_calls FROM (
  SELECT expected_max_cost FROM public.text_ai_attempts WHERE tenant_id=plan.tenant_id AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
  UNION ALL SELECT expected_max_cost FROM public.video_model_attempts WHERE tenant_id=plan.tenant_id AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') attempts;
 IF run_calls>=(cfg.payload->>'max_calls_per_run')::int OR day_calls>=(cfg.payload->>'max_calls_per_day')::int
  OR run_total+expected>(cfg.payload->>'per_run_usd')::numeric OR day_total+expected>(cfg.payload->>'per_day_usd')::numeric THEN
  RAISE EXCEPTION 'Model reservation exceeds explicit shared budget' USING ERRCODE='23514'; END IF;
 INSERT INTO public.skill_runs(tenant_id,workflow_run_id,step_key,skill_identifier,skill_version,input_schema_version,output_schema_version,
  prompt_version,provider,model,adapter,attempt,input_hash,status,is_mock,input_tokens,output_tokens,cost)
 VALUES(plan.tenant_id,plan.workflow_run_id,'video:'||pid::text||':SCRIPT','video.write_script','1.0.0',1,2,'video-writer-model-v1',
  'openai',cfg.payload->>'model','openai-responses-video-v1',1,inputhash,'RUNNING',false,NULL,NULL,NULL) RETURNING id INTO sid;
 INSERT INTO public.cost_events(tenant_id,workflow_run_id,skill_run_id,provider,model,input_tokens,output_tokens,cost,currency,price_version)
 VALUES(plan.tenant_id,plan.workflow_run_id,sid,'openai',cfg.payload->>'model',NULL,NULL,NULL,'USD','text-ai-policy:'||cfg.id::text);
 INSERT INTO public.video_plan_steps(tenant_id,video_plan_id,workflow_run_id,skill_run_id,stage,input,input_hash,status)
 VALUES(plan.tenant_id,pid,plan.workflow_run_id,sid,'SCRIPT',p,inputhash,'RUNNING') RETURNING id INTO stepid;
 INSERT INTO public.video_model_attempts(tenant_id,video_plan_id,workflow_run_id,step_id,skill_run_id,policy_id,context,context_hash,
  request,request_hash,reserved_input_tokens,reserved_output_tokens,expected_max_cost,status)
 VALUES(plan.tenant_id,pid,plan.workflow_run_id,stepid,sid,cfg.id,ctx,private.visual_hash(ctx),p,inputhash,input_bound,output_bound,expected,'RUNNING') RETURNING id INTO result;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 SELECT plan.tenant_id,plan.workflow_run_id,public.context_principal(),'VIDEO_MODEL_RESERVED',w.correlation_id,
  jsonb_build_object('video_plan_id',pid,'attempt_id',result,'skill_run_id',sid,'expected_max_cost',expected)
 FROM public.workflow_runs w WHERE w.tenant_id=plan.tenant_id AND w.id=plan.workflow_run_id;
 RETURN result;
END $$;

CREATE FUNCTION public.finish_video_model_attempt(aid uuid,p jsonb,category text DEFAULT NULL) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE a public.video_model_attempts; plan public.video_plans; w public.workflow_runs; cfg public.text_ai_policies;
 meta jsonb; inp int; outp int; terminal text; completed timestamptz:=clock_timestamp(); validation jsonb;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO a FROM public.video_model_attempts WHERE tenant_id=public.context_tenant() AND id=aid;
 IF a.id IS NULL THEN RAISE EXCEPTION 'Video model attempt not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=a.tenant_id AND id=a.workflow_run_id FOR UPDATE;
 SELECT * INTO plan FROM public.video_plans WHERE tenant_id=a.tenant_id AND id=a.video_plan_id FOR UPDATE;
 PERFORM 1 FROM public.video_plan_steps WHERE tenant_id=a.tenant_id AND id=a.step_id FOR UPDATE;
 SELECT * INTO a FROM public.video_model_attempts WHERE tenant_id=a.tenant_id AND id=aid FOR UPDATE;
 SELECT * INTO cfg FROM public.text_ai_policies WHERE tenant_id=a.tenant_id AND id=a.policy_id;
 IF a.status<>'RUNNING' OR (category IS NOT NULL AND category !~ '^[A-Z][A-Z0-9_]{0,79}$') THEN
  RAISE EXCEPTION 'Active video model attempt and safe result required' USING ERRCODE='23514'; END IF;
 meta:=p->'execution';
 IF meta IS NOT NULL AND meta<>'null'::jsonb THEN
  IF meta->>'provider' IS DISTINCT FROM 'openai' OR meta->>'model' IS DISTINCT FROM cfg.payload->>'model'
   OR meta->>'adapter' IS DISTINCT FROM 'openai-responses-video-v1' OR meta->>'prompt_version' IS DISTINCT FROM 'video-writer-model-v1'
   OR meta->'cost' IS DISTINCT FROM 'null'::jsonb OR meta->'is_mock' IS DISTINCT FROM 'false'::jsonb OR octet_length(meta::text)>10000 THEN
   RAISE EXCEPTION 'Invalid video model execution metadata' USING ERRCODE='23514'; END IF;
  IF meta->'input_tokens'<>'null'::jsonb AND NOT private.media_integer(meta,'input_tokens',0,1000000000) THEN RAISE EXCEPTION 'Invalid usage' USING ERRCODE='23514'; END IF;
  IF meta->'output_tokens'<>'null'::jsonb AND NOT private.media_integer(meta,'output_tokens',0,1000000000) THEN RAISE EXCEPTION 'Invalid usage' USING ERRCODE='23514'; END IF;
  inp:=(meta->>'input_tokens')::int; outp:=(meta->>'output_tokens')::int;
 END IF;
 IF category IS NULL THEN
  IF a.context_hash IS DISTINCT FROM private.visual_hash(private.video_model_context(a.video_plan_id))
   OR NOT private.media_keys(p,ARRAY['script','execution']) OR jsonb_typeof(meta) IS DISTINCT FROM 'object' THEN
   RAISE EXCEPTION 'Current exact video model result required' USING ERRCODE='23514'; END IF;
  validation:=private.video_validation(plan,(SELECT output FROM public.video_plan_steps WHERE tenant_id=a.tenant_id AND video_plan_id=plan.id AND stage='BRIEF'),p->'script');
  IF EXISTS(SELECT 1 FROM jsonb_array_elements(validation->'findings') f WHERE f->>'code' IN ('UNSUPPORTED_CLAIM','DISCLOSURE')) THEN
   RAISE EXCEPTION 'Model output cannot change approved evidence or disclosure' USING ERRCODE='23514'; END IF;
  terminal:='SUCCEEDED';
 ELSE terminal:=CASE WHEN category='UNKNOWN_OUTCOME' THEN 'UNKNOWN_OUTCOME' ELSE 'FAILED' END;
 END IF;
 UPDATE public.video_model_attempts SET status=terminal,result=CASE WHEN terminal='SUCCEEDED' THEN p ELSE NULL END,
  execution=meta,error_category=category,ended_at=completed WHERE tenant_id=a.tenant_id AND id=a.id;
 IF terminal='SUCCEEDED' THEN
  UPDATE public.video_plan_steps SET status=terminal,output=p->'script',ended_at=completed WHERE tenant_id=a.tenant_id AND id=a.step_id;
  INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
  VALUES(a.tenant_id,a.workflow_run_id,public.context_principal(),'VIDEO_SKILL_COMPLETED',w.correlation_id,
   jsonb_build_object('video_plan_id',plan.id,'skill_run_id',a.skill_run_id,'stage','SCRIPT'));
 ELSE
  UPDATE public.video_plan_steps SET status=terminal,ended_at=completed WHERE tenant_id=a.tenant_id AND id=a.step_id;
 END IF;
 UPDATE public.skill_runs SET status=CASE WHEN terminal='SUCCEEDED' THEN 'SUCCEEDED' ELSE 'FAILED' END,
  ended_at=completed,latency_ms=extract(epoch FROM completed-a.started_at)*1000,error_category=category,retryable=false,
  input_tokens=inp,output_tokens=outp,cost=NULL,output=CASE WHEN terminal='SUCCEEDED' THEN p->'script' ELSE NULL END,
  research_version_id=plan.research_version_id WHERE tenant_id=a.tenant_id AND id=a.skill_run_id;
 UPDATE public.cost_events SET input_tokens=inp,output_tokens=outp WHERE tenant_id=a.tenant_id AND skill_run_id=a.skill_run_id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(a.tenant_id,a.workflow_run_id,public.context_principal(),'VIDEO_MODEL_FINISHED',w.correlation_id,
  jsonb_build_object('video_plan_id',plan.id,'attempt_id',a.id,'skill_run_id',a.skill_run_id,'status',terminal,'error_category',category));
END $$;

-- Completing a paid SCRIPT through the generic step function may not bypass its attempt.
CREATE FUNCTION private.guard_video_model_step() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF NEW.status='SUCCEEDED' AND EXISTS(SELECT 1 FROM public.skill_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.skill_run_id AND provider='openai')
  AND NOT EXISTS(SELECT 1 FROM public.video_model_attempts WHERE tenant_id=NEW.tenant_id AND step_id=NEW.id AND status='SUCCEEDED' AND result->'script'=NEW.output) THEN
  RAISE EXCEPTION 'Exact completed model attempt required' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER model_completion BEFORE UPDATE ON video_plan_steps FOR EACH ROW EXECUTE FUNCTION private.guard_video_model_step();
REVOKE ALL ON FUNCTION private.guard_video_model_history(),private.video_model_context(uuid),private.guard_video_model_step() FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION public.reserve_video_model_attempt(uuid,uuid,jsonb,text),public.finish_video_model_attempt(uuid,jsonb,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reserve_video_model_attempt(uuid,uuid,jsonb,text),public.finish_video_model_attempt(uuid,jsonb,text) TO mediaos_runtime;

-- Carousel and video share every reservation ceiling in both directions.
CREATE OR REPLACE FUNCTION public.reserve_text_ai_attempt(wid uuid,policy uuid,p jsonb,inputhash text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE w public.workflow_runs; cfg public.text_ai_policies; prev public.text_ai_attempts; ctx jsonb; n int; result uuid; sid uuid;
 input_bound int; output_bound int; expected numeric; run_total numeric; day_total numeric; run_calls int; day_calls int;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 ctx:=private.text_ai_context(wid);
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid;
 IF w.state<>'CONTENT_GENERATING' OR inputhash IS DISTINCT FROM private.visual_hash(p) THEN RAISE EXCEPTION 'Creator checkpoint and exact input required' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('text-ai-budget:'||w.tenant_id::text,0));
 SELECT * INTO cfg FROM public.text_ai_policies WHERE tenant_id=w.tenant_id ORDER BY version DESC LIMIT 1;
 IF cfg.id IS DISTINCT FROM policy OR NOT (cfg.payload->>'enabled')::boolean OR (cfg.payload->>'expires_at')::timestamptz<=clock_timestamp() THEN
 RAISE EXCEPTION 'Current enabled model policy required' USING ERRCODE='23514'; END IF;
 IF NOT private.media_keys(p,ARRAY['model','store','max_output_tokens','input','text']) OR p->'store' IS DISTINCT FROM 'false'::jsonb
 OR p->>'model' IS DISTINCT FROM cfg.payload->>'model' OR p->'max_output_tokens' IS DISTINCT FROM cfg.payload->'max_output_tokens'
 OR octet_length(p::text)>(cfg.payload->>'max_input_bytes')::int OR p->'text'->'format'->'strict' IS DISTINCT FROM 'true'::jsonb
 OR p->'text'->'format'->>'type' IS DISTINCT FROM 'json_schema' THEN RAISE EXCEPTION 'Bounded structured request required' USING ERRCODE='23514'; END IF;
 SELECT * INTO prev FROM public.text_ai_attempts WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id ORDER BY attempt DESC LIMIT 1;
 IF prev.id IS NOT NULL AND (prev.status<>'FAILED' OR NOT prev.retryable OR prev.retry_at>clock_timestamp()
 OR prev.policy_id<>policy OR prev.request_hash<>inputhash OR prev.context_hash<>private.visual_hash(ctx)) THEN
 RAISE EXCEPTION 'Attempt cannot be replayed or inputs changed' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT 1 FROM public.skill_runs WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id AND step_key='content.carousel' AND provider<>'openai') THEN
 RAISE EXCEPTION 'An existing creator checkpoint cannot switch providers' USING ERRCODE='23514'; END IF;
 n:=coalesce(prev.attempt,0)+1;
 input_bound:=octet_length(p::text)+4096; output_bound:=(cfg.payload->>'max_output_tokens')::int;
 expected:=ceil((input_bound*(cfg.payload->>'input_usd_per_million_tokens')::numeric
 +output_bound*(cfg.payload->>'output_usd_per_million_tokens')::numeric))/1000000;
 SELECT coalesce(sum(expected_max_cost),0),count(*) INTO run_total,run_calls FROM (
 SELECT expected_max_cost FROM public.text_ai_attempts WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id
 UNION ALL SELECT expected_max_cost FROM public.video_model_attempts WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id) attempts;
 SELECT coalesce(sum(expected_max_cost),0),count(*) INTO day_total,day_calls FROM (
 SELECT expected_max_cost FROM public.text_ai_attempts WHERE tenant_id=w.tenant_id AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
 UNION ALL SELECT expected_max_cost FROM public.video_model_attempts WHERE tenant_id=w.tenant_id AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') attempts;
 IF run_calls>=(cfg.payload->>'max_calls_per_run')::int OR day_calls>=(cfg.payload->>'max_calls_per_day')::int
 OR run_total+expected>(cfg.payload->>'per_run_usd')::numeric OR day_total+expected>(cfg.payload->>'per_day_usd')::numeric THEN
 RAISE EXCEPTION 'Model reservation exceeds explicit budget' USING ERRCODE='23514'; END IF;
 INSERT INTO public.skill_runs(tenant_id,workflow_run_id,step_key,skill_identifier,skill_version,input_schema_version,output_schema_version,
 prompt_version,provider,model,adapter,attempt,input_hash,status,is_mock,input_tokens,output_tokens,cost)
 VALUES(w.tenant_id,w.id,'content.carousel','content.carousel','2.0.0',1,1,'creator-selection-v1','openai',cfg.payload->>'model','openai-responses-selection-v1',n,inputhash,'RUNNING',false,NULL,NULL,NULL) RETURNING id INTO sid;
 INSERT INTO public.cost_events(tenant_id,workflow_run_id,skill_run_id,provider,model,input_tokens,output_tokens,cost,currency,price_version)
 VALUES(w.tenant_id,w.id,sid,'openai',cfg.payload->>'model',NULL,NULL,NULL,'USD','text-ai-policy:'||cfg.id::text);
 INSERT INTO public.text_ai_attempts(tenant_id,workflow_run_id,skill_run_id,policy_id,research_version_id,brief_id,influencer_version_id,
 attempt,context,context_hash,request,request_hash,reserved_input_tokens,reserved_output_tokens,expected_max_cost,status)
 VALUES(w.tenant_id,w.id,sid,cfg.id,w.research_version_id,w.brief_id,w.influencer_version_id,n,ctx,private.visual_hash(ctx),p,inputhash,input_bound,output_bound,expected,'RUNNING') RETURNING id INTO result;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(w.tenant_id,w.id,public.context_principal(),'TEXT_AI_RESERVED',w.correlation_id,jsonb_build_object('attempt_id',result,'skill_run_id',sid,'attempt',n,'expected_max_cost',expected));
 RETURN result; END $$;
