-- Planning is free, but its duration and complete narration must fit the customer's
-- available video allowance. This snapshot is immutable with the plan's lineage.
-- NULL retains the exact validator result for plans created before this migration.
ALTER TABLE public.video_plans ADD COLUMN allowance jsonb;

CREATE FUNCTION public.video_allowance(iid uuid, operation uuid DEFAULT NULL) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE tid uuid:=public.context_tenant(); summary jsonb; slot jsonb; a private.billing_accounts;
 u private.billing_usage; remaining int; cap int:=60; narration int; active boolean:=true;
 eligible boolean:=true; paid boolean:=true; blockers jsonb:='[]'; selected text;
BEGIN
 IF tid IS NULL OR public.context_principal() IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='42501'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.influencers WHERE tenant_id=tid AND id=iid) THEN RAISE EXCEPTION 'Influencer not found' USING ERRCODE='P0002'; END IF;
 IF operation IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.media_runs WHERE tenant_id=tid AND influencer_id=iid AND id=operation) THEN
  RAISE EXCEPTION 'Media run not found' USING ERRCODE='P0002'; END IF;
 summary:=public.billing_summary();
 SELECT b.* INTO a FROM private.billing_accounts b JOIN private.billing_tenants t ON t.account_id=b.id WHERE t.tenant_id=tid;
 IF a.id IS NOT NULL THEN
  SELECT value INTO slot FROM jsonb_array_elements(summary->'influencers') WHERE value->>'influencer_id'=iid::text;
  selected:=slot->>'plan'; active:=coalesce((slot->>'active')::boolean,false);
  SELECT * INTO u FROM private.billing_usage WHERE tenant_id=tid AND kind='VIDEO' AND operation_id=operation;
  IF slot IS NULL THEN active:=false; END IF;
  IF NOT a.owner_exempt THEN
   cap:=coalesce((slot->>'video_seconds')::int,15); narration:=cap*10;
   remaining:=greatest(0,coalesce((slot->>'video_limit')::int,0)-coalesce((slot->>'video_used')::int,0));
   IF u.duration_limit IS NOT NULL THEN cap:=u.duration_limit; narration:=cap*10; END IF;
   IF a.payment_review_required THEN
    active:=false; blockers:=blockers||jsonb_build_array(jsonb_build_object('code','PAYMENT_REVIEW','message','Payment review is required before new generation.'));
   ELSIF NOT active THEN
    blockers:=blockers||jsonb_build_array(jsonb_build_object('code','SUBSCRIPTION_INACTIVE','message','An active influencer subscription is required before new generation.'));
   END IF;
   IF remaining=0 AND coalesce(u.status,'') NOT IN ('RESERVED','SETTLED') THEN
    eligible:=false; blockers:=blockers||jsonb_build_array(jsonb_build_object('code','VIDEO_ALLOWANCE_EXHAUSTED','message','No video allowance remains. A confirmed failed run may release its allowance; uncertain submissions require reconciliation.'));
   END IF;
   IF u.status IN ('RELEASED','UNKNOWN_OUTCOME') THEN
    eligible:=false; blockers:=blockers||jsonb_build_array(jsonb_build_object('code','VIDEO_RESERVATION_TERMINAL','message','This video reservation cannot be replayed. Use a new reviewed request after any required reconciliation.'));
   END IF;
  END IF;
  IF a.environment='sandbox' THEN
   paid:=false; blockers:=blockers||jsonb_build_array(jsonb_build_object('code','PRACTICE_ACCOUNT','message','This practice account can draft videos but cannot use paid providers.'));
  END IF;
 END IF;
 RETURN jsonb_build_object('schema_version',1,'status',summary->>'status','plan',selected,
  'max_duration_seconds',least(60,cap),'max_narration_characters',narration,'remaining',remaining,
  'reservation_status',u.status,'can_plan',active AND eligible,'can_use_paid_model',active AND eligible AND paid,
  'can_generate',active AND eligible AND paid,'platform_managed',a.id IS NOT NULL AND NOT a.owner_exempt,'blockers',blockers);
END $$;

ALTER FUNCTION private.video_validation(public.video_plans,jsonb,jsonb) RENAME TO video_validation_0027;
CREATE FUNCTION private.video_validation(p public.video_plans,brief jsonb,script jsonb) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE verdict jsonb; cap int;
BEGIN
 verdict:=private.video_validation_0027(p,brief,script);
 cap:=(p.allowance->>'max_narration_characters')::int;
 IF cap IS NOT NULL AND length(script->>'text')>cap AND verdict->>'status'<>'BLOCKED' THEN
  verdict:=jsonb_set(verdict,'{status}','"REVISION_REQUIRED"'::jsonb);
  verdict:=jsonb_set(verdict,'{findings}',verdict->'findings'||jsonb_build_array(jsonb_build_object(
   'code','NARRATION_ALLOWANCE','message','The complete facts, story and AI disclosure exceed the narration allowance. Choose a shorter complete fact or a different allowance; do not truncate factual evidence.','field','script.text')));
 END IF;
 RETURN verdict;
END $$;

-- Safe local recovery is deliberately unavailable once any avatar submission
-- exists, or while any provider result is running/uncertain. Provider costs stay.
CREATE FUNCTION public.block_media_preflight(runid uuid,category text,findings jsonb DEFAULT '[]') RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.media_runs; wid uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF category IS NULL OR category NOT IN ('TIMELINE_REVISION_REQUIRED','SPEECH_DURATION_EXCEEDED') THEN RAISE EXCEPTION 'Safe preflight category required' USING ERRCODE='23514'; END IF;
 IF jsonb_typeof(findings) IS DISTINCT FROM 'array' OR jsonb_array_length(findings)>5 OR EXISTS(SELECT 1 FROM jsonb_array_elements(findings) f
  WHERE NOT private.media_keys(f,ARRAY['code','message','block_id']) OR jsonb_typeof(f->'code') IS DISTINCT FROM 'string'
   OR f->>'code' !~ '^[A-Z][A-Z0-9_]{0,79}$' OR jsonb_typeof(f->'message') IS DISTINCT FROM 'string' OR length(f->>'message') NOT BETWEEN 1 AND 240
   OR (f->'block_id'<>'null'::jsonb AND (jsonb_typeof(f->'block_id') IS DISTINCT FROM 'string' OR length(f->>'block_id')>100))) THEN
  RAISE EXCEPTION 'Bounded safe layout findings required' USING ERRCODE='23514'; END IF;
 SELECT workflow_run_id INTO wid FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 IF r.id IS NULL THEN RAISE EXCEPTION 'Media run not found' USING ERRCODE='P0002'; END IF;
 IF r.status='BLOCKED' AND r.error_category=category THEN RETURN; END IF;
 IF r.status NOT IN ('CREATED','SPEECH_READY','IMAGE_READY','ASSETS_READY')
  OR EXISTS(SELECT 1 FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND (stage='AVATAR_SUBMIT' OR status IN ('RUNNING','UNKNOWN_OUTCOME'))) THEN
  RAISE EXCEPTION 'Only definite pre-submission failures can release allowance' USING ERRCODE='23514'; END IF;
 PERFORM private.check_media_current(r);
 UPDATE public.media_runs SET status='BLOCKED',error_category=category,next_poll_at=NULL,ended_at=clock_timestamp(),updated_at=clock_timestamp() WHERE tenant_id=r.tenant_id AND id=r.id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(r.tenant_id,r.workflow_run_id,public.context_principal(),'MEDIA_PREFLIGHT_BLOCKED',r.correlation_id,
  jsonb_build_object('media_run_id',r.id,'category',category,'provider_costs_retained',true,'findings',findings));
END $$;

REVOKE ALL ON FUNCTION private.video_validation_0027(public.video_plans,jsonb,jsonb),private.video_validation(public.video_plans,jsonb,jsonb) FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION public.video_allowance(uuid,uuid),public.block_media_preflight(uuid,text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.video_allowance(uuid,uuid),public.block_media_preflight(uuid,text,jsonb) TO mediaos_runtime;

CREATE FUNCTION public.media_run_current(runid uuid) RETURNS boolean
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE r public.media_runs;
BEGIN
 IF NOT(public.has_role('OPERATOR') OR public.has_role('APPROVER') OR public.has_role('ADMIN')) THEN RETURN false; END IF;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 IF r.id IS NULL THEN RETURN false; END IF;
 PERFORM private.check_media_current(r); RETURN true;
EXCEPTION WHEN check_violation OR foreign_key_violation THEN RETURN false;
END $$;
REVOKE ALL ON FUNCTION public.media_run_current(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.media_run_current(uuid) TO mediaos_runtime;


CREATE OR REPLACE FUNCTION public.start_video_plan(wid uuid,request jsonb,key text,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workflow_runs; p public.video_plans; n int; limits jsonb;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF key IS NULL OR length(key) NOT BETWEEN 1 AND 128 OR inputhash IS DISTINCT FROM private.visual_hash(jsonb_build_object('workflow_run_id',wid,'request',request))
  OR NOT private.media_keys(request,ARRAY['audience','objective','angle','target_duration_seconds','proposal','allow_model_spend','model_policy_id','model_policy_limit_usd'])
  OR jsonb_typeof(request->'allow_model_spend') IS DISTINCT FROM 'boolean'
  OR jsonb_typeof(request->'model_policy_id') NOT IN ('null','string')
  OR jsonb_typeof(request->'model_policy_limit_usd') NOT IN ('null','string')
  OR NOT private.media_integer(request,'target_duration_seconds',5,60)
  OR jsonb_typeof(request->'audience') IS DISTINCT FROM 'string' OR length(btrim(request->>'audience')) NOT BETWEEN 1 AND 250
  OR jsonb_typeof(request->'objective') IS DISTINCT FROM 'string' OR length(btrim(request->>'objective')) NOT BETWEEN 1 AND 250
  OR jsonb_typeof(request->'angle') IS DISTINCT FROM 'string' OR length(request->>'angle')>500 THEN
  RAISE EXCEPTION 'Invalid typed video request' USING ERRCODE='23514'; END IF;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 IF w.id IS NULL THEN RAISE EXCEPTION 'Workflow not found' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('video-create:'||w.tenant_id::text||':'||key,0));
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=w.tenant_id AND idempotency_key=key;
 IF p.id IS NOT NULL THEN
  IF p.input_hash IS DISTINCT FROM inputhash THEN RAISE EXCEPTION 'Video idempotency conflict' USING ERRCODE='23505'; END IF;
  RETURN p.id;
 END IF;
 PERFORM private.check_video_parent(w);
 limits:=public.video_allowance(w.influencer_id);
 IF limits->'can_plan' IS DISTINCT FROM 'true'::jsonb OR (request->>'target_duration_seconds')::int>(limits->>'max_duration_seconds')::int THEN
  RAISE EXCEPTION 'Video planning must fit an available account allowance' USING ERRCODE='23514'; END IF;
 SELECT coalesce(max(version),0)+1 INTO n FROM public.video_plans WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id;
 INSERT INTO public.video_plans(tenant_id,workflow_run_id,influencer_id,asset_version_id,research_version_id,qa_report_id,version,request,input_hash,idempotency_key,created_by,allowance)
 VALUES(w.tenant_id,w.id,w.influencer_id,w.asset_version_id,w.research_version_id,w.qa_report_id,n,request,inputhash,key,public.context_principal(),limits) RETURNING * INTO p;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(w.tenant_id,w.id,public.context_principal(),'VIDEO_PLAN_CREATED',w.correlation_id,jsonb_build_object('video_plan_id',p.id,'version',n));
 RETURN p.id;
END $$;

CREATE OR REPLACE FUNCTION public.reserve_video_model_attempt(pid uuid,policy uuid,p jsonb,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE plan public.video_plans; cfg public.text_ai_policies; ctx jsonb; result uuid; sid uuid; stepid uuid;
 input_bound int; output_bound int; expected numeric; consent_limit numeric; run_total numeric; day_total numeric; run_calls int; day_calls int;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 ctx:=private.video_model_context(pid);
 IF (SELECT public.video_allowance(influencer_id)->'can_use_paid_model' FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid) IS DISTINCT FROM 'true'::jsonb THEN
  RAISE EXCEPTION 'An available live video allowance is required before paid script generation' USING ERRCODE='23514'; END IF;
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

CREATE OR REPLACE FUNCTION private.billing_media_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
DECLARE r public.media_runs; uid uuid; cap int; measured numeric;
BEGIN
 IF TG_TABLE_NAME='media_jobs' THEN
  SELECT * INTO r FROM public.media_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.media_run_id;
  IF NEW.stage IN ('AVATAR_POLL','COMPOSE') THEN
   IF NOT EXISTS(SELECT 1 FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND stage='AVATAR_SUBMIT' AND status='SUCCEEDED') THEN
    RAISE EXCEPTION 'An authorized successful avatar submission is required' USING ERRCODE='23514'; END IF;
   -- Completion of an already reserved video is allowed after a subscription ends.
   -- This path cannot create a reservation or submit another paid provider job.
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
   -- Conservative preflight bounds paid speech before dispatch; measured audio is
   -- independently checked before avatar generation. This is not a duration claim.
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
     CASE WHEN NEW.status='UNKNOWN_OUTCOME' OR (
       EXISTS(SELECT 1 FROM public.media_jobs j WHERE j.tenant_id=NEW.tenant_id AND j.media_run_id=NEW.id
        AND (j.status='UNKNOWN_OUTCOME' OR (j.stage='AVATAR_SUBMIT' AND j.status IN ('RUNNING','SUCCEEDED'))))
       AND NOT EXISTS(SELECT 1 FROM public.media_jobs poll JOIN public.media_jobs submitted
        ON submitted.tenant_id=poll.tenant_id AND submitted.media_run_id=poll.media_run_id
        AND submitted.stage='AVATAR_SUBMIT' AND submitted.status='SUCCEEDED'
        WHERE poll.tenant_id=NEW.tenant_id AND poll.media_run_id=NEW.id AND poll.stage='AVATAR_POLL' AND poll.status='SUCCEEDED'
        AND poll.result->>'request_id'=submitted.result->>'request_id' AND poll.result->>'status' IN ('FAILED','BLOCKED','CANCELED'))
     ) THEN 'UNKNOWN_OUTCOME' ELSE 'RELEASED' END);
  END IF;
 END IF;
 RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION public.fail_media_job(jobid uuid,category text,retryable boolean,unknown boolean,retry_after_seconds integer,provider_request_id text) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE j public.media_jobs; r public.media_runs; wid uuid; runid uuid; finished timestamptz:=clock_timestamp();
 nextstatus text; retry_time timestamptz; safe_retry boolean;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF category IS NULL OR category !~ '^[A-Z][A-Z0-9_]{0,79}$' OR retryable IS NULL OR unknown IS NULL
 OR (unknown AND retryable) OR (category='POLICY_BLOCKED' AND retryable)
 OR (retry_after_seconds IS NOT NULL AND retry_after_seconds NOT BETWEEN 0 AND 86400)
 OR (provider_request_id IS NOT NULL AND provider_request_id !~ '^[A-Za-z0-9_.:-]{1,255}$') THEN
 RAISE EXCEPTION 'Safe failure category and outcome classification required' USING ERRCODE='23514'; END IF;
 SELECT workflow_run_id,media_run_id INTO wid,runid FROM public.media_jobs WHERE tenant_id=public.context_tenant() AND id=jobid;
 IF wid IS NULL THEN RAISE EXCEPTION 'Media job not found' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 SELECT * INTO j FROM public.media_jobs WHERE tenant_id=public.context_tenant() AND id=jobid FOR UPDATE;
 IF j.status<>'RUNNING' OR r.status IN ('AWAITING_APPROVAL','APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME') THEN
 RAISE EXCEPTION 'Only an active job may fail' USING ERRCODE='23514'; END IF;
 IF provider_request_id IS NOT NULL AND j.provider='deterministic' THEN
 RAISE EXCEPTION 'Only provider jobs may have a provider request ID' USING ERRCODE='23514'; END IF;
 -- A failed observation cannot establish failure of an accepted paid job.
 -- Exact provider FAILED/BLOCKED/CANCELED receipts use finish_media_job instead.
 IF j.stage='AVATAR_POLL' AND NOT retryable THEN unknown:=true; END IF;
 -- A provider may accept submission before local receipt/currentness validation
 -- fails. Keep that paid outcome held even though finish_media_job rolled back.
 IF j.stage='AVATAR_SUBMIT' AND category IN ('POLICY_BLOCKED','INVALID_MEDIA_OUTPUT','LOCAL_EXECUTION_FAILED','PROCESS_INTERRUPTED') THEN
  unknown:=true; retryable:=false;
 END IF;
 safe_retry:=retryable AND NOT unknown AND (j.stage='AVATAR_POLL' OR j.attempt<3);
 nextstatus:=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' WHEN category='POLICY_BLOCKED' THEN 'BLOCKED'
 WHEN safe_retry THEN r.status ELSE 'FAILED' END;
 IF safe_retry THEN retry_time:=finished+make_interval(secs=>greatest(coalesce(retry_after_seconds,0),CASE WHEN j.stage='AVATAR_POLL' THEN private.media_poll_delay(j.attempt) ELSE least(60,power(2,least(j.attempt-1,6))::int) END)); END IF;
 UPDATE public.media_jobs SET status=CASE WHEN unknown THEN 'UNKNOWN_OUTCOME' ELSE 'FAILED' END,
 retryable=safe_retry,retry_at=retry_time,error_category=category,ended_at=finished,failure_request_id=provider_request_id WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.skill_runs SET status='FAILED',ended_at=finished,latency_ms=greatest(0,extract(epoch FROM finished-started_at)*1000),
 retryable=safe_retry,retry_at=retry_time,error_category=category WHERE tenant_id=j.tenant_id AND id=j.skill_run_id;
 UPDATE public.media_runs SET status=nextstatus,error_category=category,updated_at=finished,
 next_poll_at=CASE WHEN j.stage='AVATAR_POLL' AND safe_retry THEN retry_time ELSE next_poll_at END,
 ended_at=CASE WHEN nextstatus IN ('BLOCKED','FAILED','UNKNOWN_OUTCOME') THEN finished ELSE NULL END
 WHERE tenant_id=r.tenant_id AND id=r.id RETURNING * INTO r;
 PERFORM private.audit_media(r,'MEDIA_JOB_FAILED',jsonb_build_object('media_job_id',j.id,'skill_run_id',j.skill_run_id,
 'stage',j.stage,'error_category',category,'retryable',safe_retry,'unknown_outcome',unknown,'provider_request_id',provider_request_id));
 END $$;
