-- The video author cannot certify factual truth or grant its own approval.
CREATE TABLE video_plans (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 workflow_run_id uuid NOT NULL, influencer_id uuid NOT NULL, asset_version_id uuid NOT NULL,
 research_version_id uuid NOT NULL, qa_report_id uuid NOT NULL,
 version integer NOT NULL CHECK(version>0), schema_version integer NOT NULL DEFAULT 1 CHECK(schema_version=1),
 request jsonb NOT NULL, input_hash text NOT NULL CHECK(input_hash ~ '^[0-9a-f]{64}$'),
 idempotency_key text NOT NULL CHECK(length(idempotency_key) BETWEEN 1 AND 128),
 status text NOT NULL DEFAULT 'CREATED' CHECK(status IN ('CREATED','AWAITING_APPROVAL','APPROVED','REJECTED','BLOCKED','REVISION_REQUIRED','FAILED')),
 payload jsonb, plan_hash text, created_by uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,workflow_run_id,version), UNIQUE(tenant_id,idempotency_key),
 UNIQUE(tenant_id,id,workflow_run_id,asset_version_id,research_version_id,qa_report_id,plan_hash),
 UNIQUE(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,workflow_run_id) REFERENCES workflow_runs(tenant_id,id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,asset_version_id,workflow_run_id,research_version_id) REFERENCES content_asset_versions(tenant_id,id,workflow_run_id,research_version_id),
 FOREIGN KEY(tenant_id,qa_report_id,workflow_run_id,asset_version_id,research_version_id) REFERENCES qa_reports(tenant_id,id,workflow_run_id,asset_version_id,research_version_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK((payload IS NULL)=(plan_hash IS NULL)), CHECK(payload IS NULL OR plan_hash=private.visual_hash(payload)),
 CHECK((status IN ('CREATED','FAILED'))=(payload IS NULL))
);
CREATE TABLE video_plan_steps (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 video_plan_id uuid NOT NULL, workflow_run_id uuid NOT NULL, skill_run_id uuid NOT NULL,
 stage text NOT NULL CHECK(stage IN ('BRIEF','SCRIPT','DIRECTOR','VALIDATOR')),
 input jsonb NOT NULL, input_hash text NOT NULL CHECK(input_hash=private.visual_hash(input)),
 output jsonb, status text NOT NULL CHECK(status IN ('RUNNING','SUCCEEDED','FAILED')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,video_plan_id,stage), UNIQUE(tenant_id,skill_run_id),
 FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id) REFERENCES video_plans(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,skill_run_id,workflow_run_id) REFERENCES skill_runs(tenant_id,id,workflow_run_id),
 CHECK((status='RUNNING')=(ended_at IS NULL)), CHECK((status='SUCCEEDED')=(output IS NOT NULL))
);
CREATE TABLE video_plan_claims (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 video_plan_id uuid NOT NULL, workflow_run_id uuid NOT NULL, research_version_id uuid NOT NULL,
 block_id text NOT NULL, fact_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,video_plan_id,block_id),
 FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id) REFERENCES video_plans(tenant_id,id,workflow_run_id),
 FOREIGN KEY(tenant_id,research_version_id,fact_id) REFERENCES research_pack_facts(tenant_id,research_version_id,fact_id)
);
CREATE TABLE video_plan_approvals (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 video_plan_id uuid NOT NULL, workflow_run_id uuid NOT NULL, asset_version_id uuid NOT NULL,
 research_version_id uuid NOT NULL, qa_report_id uuid NOT NULL, plan_hash text NOT NULL,
 decision text NOT NULL CHECK(decision IN ('APPROVE','REJECT')), approver_id uuid NOT NULL,
 human_checks jsonb NOT NULL, comment text CHECK(length(comment)<=2000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(tenant_id,id), UNIQUE(tenant_id,video_plan_id),
 FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id,asset_version_id,research_version_id,qa_report_id,plan_hash)
 REFERENCES video_plans(tenant_id,id,workflow_run_id,asset_version_id,research_version_id,qa_report_id,plan_hash),
 FOREIGN KEY(tenant_id,approver_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
CREATE INDEX video_plan_history ON video_plans(tenant_id,workflow_run_id,version);
ALTER TABLE media_runs ADD COLUMN video_plan_id uuid;
ALTER TABLE media_runs ADD FOREIGN KEY(tenant_id,video_plan_id,workflow_run_id) REFERENCES video_plans(tenant_id,id,workflow_run_id);

CREATE FUNCTION private.guard_video_plan_history() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Video history is immutable' USING ERRCODE='23514'; END IF;
 IF TG_TABLE_NAME='video_plans' THEN
  IF (to_jsonb(OLD)-ARRAY['status','payload','plan_hash','updated_at']) IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','payload','plan_hash','updated_at'])
   OR (OLD.payload IS NOT NULL AND (NEW.payload IS DISTINCT FROM OLD.payload OR NEW.plan_hash IS DISTINCT FROM OLD.plan_hash))
   OR OLD.status NOT IN ('CREATED','AWAITING_APPROVAL')
   OR (OLD.status='AWAITING_APPROVAL' AND NEW.status NOT IN ('APPROVED','REJECTED')) THEN
   RAISE EXCEPTION 'Video plan lineage, completed output and decisions are immutable' USING ERRCODE='23514'; END IF;
 ELSE
  IF OLD.status<>'RUNNING' OR (to_jsonb(OLD)-ARRAY['status','output','ended_at']) IS DISTINCT FROM (to_jsonb(NEW)-ARRAY['status','output','ended_at']) THEN
   RAISE EXCEPTION 'Video step history is immutable' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON video_plans FOR EACH ROW EXECUTE FUNCTION private.guard_video_plan_history();
CREATE TRIGGER history BEFORE UPDATE OR DELETE ON video_plan_steps FOR EACH ROW EXECUTE FUNCTION private.guard_video_plan_history();
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON video_plan_claims FOR EACH ROW EXECUTE FUNCTION immutable_record();
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON video_plan_approvals FOR EACH ROW EXECUTE FUNCTION immutable_record();
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['video_plans','video_plan_steps','video_plan_claims','video_plan_approvals'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant())',t);
  EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,mediaos_runtime',t);
  EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
 END LOOP;
END $$;

CREATE FUNCTION private.check_video_parent(w public.workflow_runs) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF w.id IS NULL OR w.tenant_id IS DISTINCT FROM public.context_tenant() OR w.state IS DISTINCT FROM 'APPROVED'
  OR NOT EXISTS(SELECT 1 FROM public.approval_records a WHERE a.tenant_id=w.tenant_id AND a.workflow_run_id=w.id
    AND a.asset_version_id=w.asset_version_id AND a.research_version_id=w.research_version_id AND a.qa_report_id=w.qa_report_id AND a.decision='APPROVE')
  OR NOT EXISTS(SELECT 1 FROM public.qa_reports q WHERE q.tenant_id=w.tenant_id AND q.id=w.qa_report_id AND q.status='PASS')
  OR EXISTS(SELECT 1 FROM public.qa_reports q WHERE q.tenant_id=w.tenant_id AND q.asset_version_id=w.asset_version_id AND q.status='BLOCKED')
  OR jsonb_array_length(public.qa_findings(w.id))>0 THEN
  RAISE EXCEPTION 'Exact approved content and fresh verified evidence required' USING ERRCODE='23514'; END IF;
END $$;
CREATE FUNCTION private.check_video_plan(p public.video_plans) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workflow_runs;
BEGIN
 IF p.tenant_id IS DISTINCT FROM public.context_tenant() THEN RAISE EXCEPTION 'Tenant mismatch' USING ERRCODE='42501'; END IF;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=p.tenant_id AND id=p.workflow_run_id FOR UPDATE;
 PERFORM private.check_video_parent(w);
 IF w.asset_version_id IS DISTINCT FROM p.asset_version_id OR w.research_version_id IS DISTINCT FROM p.research_version_id
  OR w.qa_report_id IS DISTINCT FROM p.qa_report_id OR w.influencer_id IS DISTINCT FROM p.influencer_id
  OR EXISTS(SELECT 1 FROM public.video_plans n WHERE n.tenant_id=p.tenant_id AND n.workflow_run_id=p.workflow_run_id AND n.version>p.version) THEN
  RAISE EXCEPTION 'Latest exact video plan and parent revisions required' USING ERRCODE='23514'; END IF;
END $$;
CREATE FUNCTION public.video_plan_current(pid uuid) RETURNS boolean
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans;
BEGIN
 IF NOT(public.has_role('OPERATOR') OR public.has_role('APPROVER') OR public.has_role('ADMIN')) THEN RETURN false; END IF;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 IF p.id IS NULL THEN RETURN false; END IF;
 PERFORM private.check_video_plan(p); RETURN true;
EXCEPTION WHEN check_violation OR foreign_key_violation THEN RETURN false;
END $$;

CREATE FUNCTION public.start_video_plan(wid uuid,request jsonb,key text,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workflow_runs; p public.video_plans; n int;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF key IS NULL OR length(key) NOT BETWEEN 1 AND 128 OR inputhash IS DISTINCT FROM private.visual_hash(jsonb_build_object('workflow_run_id',wid,'request',request))
  OR NOT private.media_keys(request,ARRAY['audience','objective','angle','target_duration_seconds','proposal','allow_model_spend','model_policy_id','model_policy_limit_usd'])
  OR jsonb_typeof(request->'allow_model_spend') IS DISTINCT FROM 'boolean'
  OR jsonb_typeof(request->'model_policy_id') NOT IN ('null','string')
  OR jsonb_typeof(request->'model_policy_limit_usd') NOT IN ('null','string')
  OR NOT private.media_integer(request,'target_duration_seconds',20,60)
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
 SELECT coalesce(max(version),0)+1 INTO n FROM public.video_plans WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id;
 INSERT INTO public.video_plans(tenant_id,workflow_run_id,influencer_id,asset_version_id,research_version_id,qa_report_id,version,request,input_hash,idempotency_key,created_by)
 VALUES(w.tenant_id,w.id,w.influencer_id,w.asset_version_id,w.research_version_id,w.qa_report_id,n,request,inputhash,key,public.context_principal()) RETURNING * INTO p;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(w.tenant_id,w.id,public.context_principal(),'VIDEO_PLAN_CREATED',w.correlation_id,jsonb_build_object('video_plan_id',p.id,'version',n));
 RETURN p.id;
END $$;

CREATE FUNCTION public.start_video_step(pid uuid,stage_name text,inputs jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans; step public.video_plan_steps; sid uuid; provider_name text; identifier text; predecessor text; wid uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id INTO wid FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid FOR UPDATE;
 IF p.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_video_plan(p);
 IF p.status<>'CREATED' OR stage_name NOT IN ('BRIEF','SCRIPT','DIRECTOR','VALIDATOR') OR jsonb_typeof(inputs) IS DISTINCT FROM 'object' THEN
  RAISE EXCEPTION 'Valid current video step required' USING ERRCODE='23514'; END IF;
 SELECT * INTO step FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage=stage_name;
 IF step.id IS NOT NULL THEN
  IF step.input_hash IS DISTINCT FROM private.visual_hash(inputs) THEN RAISE EXCEPTION 'Step input changed' USING ERRCODE='23514'; END IF;
  RETURN step.id;
 END IF;
 predecessor:=CASE stage_name WHEN 'SCRIPT' THEN 'BRIEF' WHEN 'DIRECTOR' THEN 'SCRIPT' WHEN 'VALIDATOR' THEN 'DIRECTOR' END;
 IF predecessor IS NOT NULL AND NOT EXISTS(SELECT 1 FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage=predecessor AND status='SUCCEEDED') THEN
  RAISE EXCEPTION 'Upstream video step incomplete' USING ERRCODE='23514'; END IF;
 provider_name:=CASE WHEN stage_name='SCRIPT' THEN 'mock' ELSE 'deterministic' END;
 identifier:=CASE stage_name WHEN 'BRIEF' THEN 'video.build_brief' WHEN 'SCRIPT' THEN 'video.write_script' WHEN 'DIRECTOR' THEN 'video.direct' ELSE 'video.validate' END;
 INSERT INTO public.skill_runs(tenant_id,workflow_run_id,skill_identifier,skill_version,input_schema_version,output_schema_version,prompt_version,
 provider,model,adapter,attempt,step_key,input_hash,status,is_mock,cost)
 VALUES(p.tenant_id,p.workflow_run_id,identifier,'1.0.0',1,CASE WHEN stage_name IN ('SCRIPT','DIRECTOR') THEN 2 ELSE 1 END,
 identifier||'-v1',provider_name,CASE WHEN provider_name='mock' THEN 'mock-video-writer' ELSE 'deterministic' END,'video-plan-v1',1,
 'video:'||p.id::text||':'||stage_name,private.visual_hash(inputs),'RUNNING',provider_name='mock',0) RETURNING id INTO sid;
 INSERT INTO public.cost_events(tenant_id,workflow_run_id,skill_run_id,provider,model,input_tokens,output_tokens,cost,currency,price_version)
 VALUES(p.tenant_id,p.workflow_run_id,sid,provider_name,CASE WHEN provider_name='mock' THEN 'mock-video-writer' ELSE 'deterministic' END,0,0,0,'USD',provider_name||'-zero-v1');
 INSERT INTO public.video_plan_steps(tenant_id,video_plan_id,workflow_run_id,skill_run_id,stage,input,input_hash,status)
 VALUES(p.tenant_id,p.id,p.workflow_run_id,sid,stage_name,inputs,private.visual_hash(inputs),'RUNNING') RETURNING id INTO sid;
 RETURN sid;
END $$;
CREATE FUNCTION public.finish_video_step(stepid uuid,result jsonb) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE s public.video_plan_steps; p public.video_plans; finished timestamptz:=clock_timestamp();
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO s FROM public.video_plan_steps WHERE tenant_id=public.context_tenant() AND id=stepid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=s.workflow_run_id FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=s.video_plan_id FOR UPDATE;
 IF s.id IS NULL OR p.id IS NULL THEN RAISE EXCEPTION 'Video step not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_video_plan(p);
 SELECT * INTO s FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND id=stepid FOR UPDATE;
 IF s.status='SUCCEEDED' THEN
  IF s.output IS DISTINCT FROM result THEN RAISE EXCEPTION 'Completed output changed' USING ERRCODE='23514'; END IF;
  RETURN;
 END IF;
 IF p.status<>'CREATED' OR s.status<>'RUNNING' OR jsonb_typeof(result) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'Typed video output required' USING ERRCODE='23514'; END IF;
 UPDATE public.video_plan_steps SET output=result,status='SUCCEEDED',ended_at=finished WHERE tenant_id=p.tenant_id AND id=s.id;
 UPDATE public.skill_runs SET output=result,status='SUCCEEDED',ended_at=finished,latency_ms=extract(epoch FROM(finished-started_at))*1000 WHERE tenant_id=p.tenant_id AND id=s.skill_run_id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 SELECT p.tenant_id,p.workflow_run_id,public.context_principal(),'VIDEO_SKILL_COMPLETED',w.correlation_id,
 jsonb_build_object('video_plan_id',p.id,'skill_run_id',s.skill_run_id,'stage',s.stage) FROM public.workflow_runs w WHERE w.tenant_id=p.tenant_id AND w.id=p.workflow_run_id;
END $$;

CREATE FUNCTION private.video_validation(p public.video_plans,brief jsonb,script jsonb) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE b jsonb; shot jsonb; ids text[]:='{}'; narration text:=''; creatives jsonb:='[]'; findings jsonb:='[]'; f public.facts;
 i integer:=0; words int; estimate numeric; disclosure text; language text; hooks int:=0; takeaways int:=0; ctas int:=0; facts int:=0; disclosures int:=0;
BEGIN
 SELECT a.payload->>'disclosure',a.payload->>'language' INTO disclosure,language FROM public.content_asset_versions a WHERE a.tenant_id=p.tenant_id AND a.id=p.asset_version_id;
 IF NOT private.media_keys(brief,ARRAY['schema_version','audience','objective','angle','language','target_duration_seconds','disclosure','uncertainty','opportunity_context'])
  OR brief->'schema_version' IS DISTINCT FROM '1'::jsonb OR brief->'audience' IS DISTINCT FROM p.request->'audience'
  OR brief->'objective' IS DISTINCT FROM p.request->'objective' OR brief->'angle' IS DISTINCT FROM p.request->'angle'
  OR brief->'target_duration_seconds' IS DISTINCT FROM p.request->'target_duration_seconds' OR brief->>'disclosure' IS DISTINCT FROM disclosure
   OR brief->>'language' IS DISTINCT FROM language
   OR brief->'opportunity_context' IS DISTINCT FROM (SELECT coalesce(payload->'opportunity_context','null'::jsonb) FROM public.research_pack_versions WHERE tenant_id=p.tenant_id AND id=p.research_version_id)
   OR brief->'uncertainty' IS DISTINCT FROM (SELECT coalesce(payload->'opportunity_context'->'uncertainty','[]'::jsonb) FROM public.research_pack_versions WHERE tenant_id=p.tenant_id AND id=p.research_version_id) THEN
  RAISE EXCEPTION 'Brief must preserve current configuration and requested intent' USING ERRCODE='23514'; END IF;
 IF NOT private.media_keys(script,ARRAY['schema_version','language','text','disclosure','blocks','shots'])
  OR script->'schema_version' IS DISTINCT FROM '2'::jsonb OR script->>'language' IS DISTINCT FROM language
  OR script->>'disclosure' IS DISTINCT FROM disclosure OR jsonb_typeof(script->'blocks') IS DISTINCT FROM 'array'
  OR jsonb_array_length(script->'blocks') NOT BETWEEN 5 AND 10 OR jsonb_typeof(script->'shots') IS DISTINCT FROM 'array'
  OR jsonb_array_length(script->'shots')<>jsonb_array_length(script->'blocks') THEN
  RAISE EXCEPTION 'Typed script, exact disclosure and one shot per block required' USING ERRCODE='23514'; END IF;
 FOR b IN SELECT value FROM jsonb_array_elements(script->'blocks') LOOP
  IF NOT private.media_keys(b,ARRAY['id','role','kind','text','fact_ids'])
   OR jsonb_typeof(b->'id') IS DISTINCT FROM 'string' OR jsonb_typeof(b->'role') IS DISTINCT FROM 'string'
   OR jsonb_typeof(b->'kind') IS DISTINCT FROM 'string' OR b->>'id' !~ '^[a-z][a-z0-9_]{0,49}$'
   OR b->>'id'=ANY(ids) OR b->>'role' NOT IN ('HOOK','BODY','TAKEAWAY','CTA','DISCLOSURE') OR b->>'kind' NOT IN ('FACT','CREATIVE')
   OR jsonb_typeof(b->'text') IS DISTINCT FROM 'string' OR length(b->>'text') NOT BETWEEN 1 AND 2000
   OR b->>'text'<>btrim(b->>'text') OR b->>'text' ~ '[[:cntrl:]]' OR jsonb_typeof(b->'fact_ids') IS DISTINCT FROM 'array' THEN
   RAISE EXCEPTION 'Invalid typed spoken block' USING ERRCODE='23514'; END IF;
  ids:=array_append(ids,b->>'id');
  narration:=narration||CASE WHEN narration='' THEN '' ELSE E'\n' END||(b->>'text');
  hooks:=hooks+CASE WHEN b->>'role'='HOOK' THEN 1 ELSE 0 END;
  takeaways:=takeaways+CASE WHEN b->>'role'='TAKEAWAY' THEN 1 ELSE 0 END;
  ctas:=ctas+CASE WHEN b->>'role'='CTA' THEN 1 ELSE 0 END;
  IF b->>'kind'='FACT' THEN
   facts:=facts+CASE WHEN b->>'role'='BODY' THEN 1 ELSE 0 END;
   f:=NULL;
   IF jsonb_array_length(b->'fact_ids')=1 AND (b->'fact_ids'->>0) ~ '^[0-9a-fA-F-]{36}$' THEN
    SELECT x.* INTO f FROM public.facts x JOIN public.research_pack_facts rf ON rf.tenant_id=x.tenant_id AND rf.fact_id=x.id
    WHERE x.tenant_id=p.tenant_id AND rf.research_version_id=p.research_version_id AND x.id=(b->'fact_ids'->>0)::uuid
    AND EXISTS(SELECT 1 FROM public.content_claims c JOIN public.content_asset_versions av ON av.tenant_id=c.tenant_id AND av.id=c.asset_version_id
      WHERE c.tenant_id=p.tenant_id AND c.asset_version_id=p.asset_version_id AND c.fact_id=x.id
      AND (c.field_path IN ('caption','cta') OR c.field_path ~ '^slides\.(0|[1-9][0-9]?)\.(headline|body)$')
      AND (av.payload #> string_to_array(c.field_path,'.'))->>'kind'='FACT'
      AND ((av.payload #> string_to_array(c.field_path,'.'))->'fact_ids') ? x.id::text);
   END IF;
   IF f.id IS NULL OR f.verification_status<>'VERIFIED' OR f.statement IS DISTINCT FROM b->>'text' THEN
    findings:=findings||jsonb_build_array(jsonb_build_object('code','UNSUPPORTED_CLAIM','message','Fact must quote exact allowed verified evidence.','field',b->>'id'));
   END IF;
  ELSE
   IF jsonb_array_length(b->'fact_ids')<>0 THEN RAISE EXCEPTION 'Creative text cannot carry misleading fact references' USING ERRCODE='23514'; END IF;
   IF b->>'role'<>'DISCLOSURE' THEN creatives:=creatives||jsonb_build_array(b->>'id'); END IF;
  END IF;
  IF b->>'role'='DISCLOSURE' THEN
   disclosures:=disclosures+1;
   IF b->>'text' IS DISTINCT FROM disclosure OR b->>'kind'<>'CREATIVE' OR i<>jsonb_array_length(script->'blocks')-1 THEN
    findings:=findings||jsonb_build_array(jsonb_build_object('code','DISCLOSURE','message','Exact AI disclosure must be spoken last.','field',b->>'id'));
   END IF;
  END IF;
  shot:=script->'shots'->i;
  IF NOT private.media_keys(shot,ARRAY['block_id','kind','purpose','overlay_text'])
   OR jsonb_typeof(shot->'kind') IS DISTINCT FROM 'string' OR shot->>'block_id' IS DISTINCT FROM b->>'id'
   OR shot->>'kind' NOT IN ('PRESENTER','FACT_CARD') OR jsonb_typeof(shot->'purpose') IS DISTINCT FROM 'string'
   OR length(btrim(shot->>'purpose')) NOT BETWEEN 1 AND 250
   OR (shot->>'kind'='FACT_CARD' AND (b->>'kind'<>'FACT' OR shot->>'overlay_text' IS DISTINCT FROM b->>'text'))
   OR (shot->>'kind'='PRESENTER' AND shot->'overlay_text' IS DISTINCT FROM 'null'::jsonb) THEN
   findings:=findings||jsonb_build_array(jsonb_build_object('code','UNSUPPORTED_VISUAL','message','Every shot needs purpose and exact supported text.','field',b->>'id'));
  END IF;
  i:=i+1;
 END LOOP;
 IF narration IS DISTINCT FROM script->>'text' OR length(narration)>5000 THEN RAISE EXCEPTION 'Exact bounded script assembly required' USING ERRCODE='23514'; END IF;
 IF hooks<>1 OR takeaways<>1 OR ctas<>1 OR facts<1 OR disclosures<>1 OR script->'blocks'->0->>'role'<>'HOOK' THEN
  findings:=findings||jsonb_build_array(jsonb_build_object('code','INCOMPLETE_STORY','message','One opening, sourced body, takeaway, CTA and disclosure are required.','field',NULL));
 END IF;
 words:=cardinality(regexp_split_to_array(btrim(narration),E'\\s+'));
 estimate:=round(words/2.5,2);
 IF jsonb_array_length(findings)>0 THEN
  RETURN jsonb_build_object('status','BLOCKED','findings',findings,'estimated_duration_seconds',estimate,'creative_review_required',creatives,
   'notice','Structural/evidence checks do not certify creative claims or final audiovisual quality. Exact human review is required.');
 END IF;
 IF estimate<(brief->>'target_duration_seconds')::int*0.5 OR estimate>(brief->>'target_duration_seconds')::int*1.25 THEN
  findings:=jsonb_build_array(jsonb_build_object('code','DURATION','message','Revise the script for its requested duration. Actual voice timing is checked after audition.','field',NULL));
 END IF;
 RETURN jsonb_build_object('status',CASE WHEN jsonb_array_length(findings)>0 THEN 'REVISION_REQUIRED' ELSE 'PASS' END,
  'findings',findings,'estimated_duration_seconds',estimate,'creative_review_required',creatives,
  'notice','Structural/evidence checks do not certify creative claims or final audiovisual quality. Exact human review is required.');
END $$;
CREATE FUNCTION public.fail_video_step(stepid uuid,category text) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE s public.video_plan_steps; p public.video_plans; finished timestamptz:=clock_timestamp();
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF category NOT IN ('VIDEO_STEP_INVALID','VIDEO_EXECUTION_FAILED') THEN RAISE EXCEPTION 'Safe error category required' USING ERRCODE='23514'; END IF;
 SELECT * INTO s FROM public.video_plan_steps WHERE tenant_id=public.context_tenant() AND id=stepid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=s.workflow_run_id FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=s.video_plan_id FOR UPDATE;
 SELECT * INTO s FROM public.video_plan_steps WHERE tenant_id=public.context_tenant() AND id=stepid FOR UPDATE;
 IF s.id IS NULL THEN RAISE EXCEPTION 'Video step not found' USING ERRCODE='P0002'; END IF;
 IF s.status<>'RUNNING' OR p.status<>'CREATED' OR NOT EXISTS(SELECT 1 FROM public.skill_runs WHERE tenant_id=s.tenant_id AND id=s.skill_run_id AND provider IN ('mock','deterministic')) THEN
  RAISE EXCEPTION 'Only unresolved free steps can use this failure guard' USING ERRCODE='23514'; END IF;
 UPDATE public.video_plan_steps SET status='FAILED',ended_at=finished WHERE tenant_id=s.tenant_id AND id=s.id;
 UPDATE public.skill_runs SET status='FAILED',ended_at=finished,latency_ms=greatest(0,extract(epoch FROM finished-started_at)*1000)::bigint,error_category=category,retryable=false WHERE tenant_id=s.tenant_id AND id=s.skill_run_id;
 UPDATE public.video_plans SET status='FAILED',updated_at=finished WHERE tenant_id=p.tenant_id AND id=p.id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 SELECT p.tenant_id,p.workflow_run_id,public.context_principal(),'VIDEO_PLAN_FAILED',w.correlation_id,jsonb_build_object('video_plan_id',p.id,'stage',s.stage,'category',category) FROM public.workflow_runs w WHERE w.tenant_id=p.tenant_id AND w.id=p.workflow_run_id;
END $$;
REVOKE ALL ON FUNCTION public.fail_video_step(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.fail_video_step(uuid,text) TO mediaos_runtime;
CREATE FUNCTION public.validate_video_plan(pid uuid,brief jsonb,script jsonb) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 IF p.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_video_plan(p); RETURN private.video_validation(p,brief,script);
END $$;
CREATE FUNCTION public.finish_video_plan(pid uuid,result jsonb) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans; validation jsonb; b jsonb; wid uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id INTO wid FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid FOR UPDATE;
 IF p.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_video_plan(p);
 IF p.payload IS NOT NULL THEN
  IF p.payload IS DISTINCT FROM result THEN RAISE EXCEPTION 'Completed plan changed' USING ERRCODE='23514'; END IF; RETURN;
 END IF;
 IF NOT private.media_keys(result,ARRAY['schema_version','brief','script','validation']) OR result->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR (SELECT count(*) FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND status='SUCCEEDED')<>4
  OR result->'brief' IS DISTINCT FROM (SELECT output FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage='BRIEF')
  OR result->'script' IS DISTINCT FROM (SELECT output FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage='DIRECTOR')
  OR result->'validation' IS DISTINCT FROM (SELECT output FROM public.video_plan_steps WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND stage='VALIDATOR') THEN
  RAISE EXCEPTION 'All persisted typed video steps must match the finished plan' USING ERRCODE='23514'; END IF;
 validation:=private.video_validation(p,result->'brief',result->'script');
 IF result->'validation' IS DISTINCT FROM validation THEN RAISE EXCEPTION 'Independent validator result changed' USING ERRCODE='23514'; END IF;
 UPDATE public.video_plans SET payload=result,plan_hash=private.visual_hash(result),status=CASE validation->>'status' WHEN 'PASS' THEN 'AWAITING_APPROVAL' ELSE validation->>'status' END,updated_at=clock_timestamp() WHERE tenant_id=p.tenant_id AND id=p.id;
 IF validation->>'status'='PASS' THEN
  FOR b IN SELECT value FROM jsonb_array_elements(result->'script'->'blocks') WHERE value->>'kind'='FACT' LOOP
   INSERT INTO public.video_plan_claims(tenant_id,video_plan_id,workflow_run_id,research_version_id,block_id,fact_id)
   VALUES(p.tenant_id,p.id,p.workflow_run_id,p.research_version_id,b->>'id',(b->'fact_ids'->>0)::uuid);
  END LOOP;
 END IF;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 SELECT p.tenant_id,p.workflow_run_id,public.context_principal(),'VIDEO_PLAN_VALIDATED',w.correlation_id,jsonb_build_object('video_plan_id',p.id,'status',validation->>'status') FROM public.workflow_runs w WHERE w.tenant_id=p.tenant_id AND w.id=p.workflow_run_id;
END $$;
CREATE FUNCTION public.review_video_plan(pid uuid,digest text,decision text,checks jsonb,comment text DEFAULT NULL) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans; rid uuid; wid uuid;
BEGIN
 IF NOT public.has_role('APPROVER') THEN RAISE EXCEPTION 'Approver required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id INTO wid FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid FOR UPDATE;
 IF p.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 PERFORM private.check_video_plan(p);
 IF p.status<>'AWAITING_APPROVAL' OR p.plan_hash IS DISTINCT FROM digest OR p.payload->'validation'->>'status'<>'PASS'
  OR decision IS NULL OR decision NOT IN ('APPROVE','REJECT') OR length(comment)>2000
  OR NOT private.media_keys(checks,ARRAY['evidence','creative_is_non_factual','story','shot_plan','disclosure'])
  OR EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE jsonb_typeof(value)<>'boolean')
  OR (decision='APPROVE' AND EXISTS(SELECT 1 FROM jsonb_each(checks) WHERE value<>'true'::jsonb)) THEN
  RAISE EXCEPTION 'Exact passing plan, independent creative classification and human craft review required' USING ERRCODE='23514'; END IF;
 INSERT INTO public.video_plan_approvals(tenant_id,video_plan_id,workflow_run_id,asset_version_id,research_version_id,qa_report_id,plan_hash,decision,approver_id,human_checks,comment)
 VALUES(p.tenant_id,p.id,p.workflow_run_id,p.asset_version_id,p.research_version_id,p.qa_report_id,p.plan_hash,decision,public.context_principal(),checks,comment) RETURNING id INTO rid;
 UPDATE public.video_plans SET status=CASE WHEN decision='APPROVE' THEN 'APPROVED' ELSE 'REJECTED' END,updated_at=clock_timestamp() WHERE tenant_id=p.tenant_id AND id=p.id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 SELECT p.tenant_id,p.workflow_run_id,public.context_principal(),'VIDEO_SCRIPT_HUMAN_DECISION',w.correlation_id,jsonb_build_object('video_plan_id',p.id,'plan_hash',p.plan_hash,'decision',decision,'approval_id',rid) FROM public.workflow_runs w WHERE w.tenant_id=p.tenant_id AND w.id=p.workflow_run_id;
 RETURN rid;
END $$;

ALTER FUNCTION private.check_media_current(public.media_runs) RENAME TO check_media_current_foundation;
CREATE FUNCTION private.check_media_current(r public.media_runs) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans;
BEGIN
 PERFORM private.check_media_current_foundation(r);
 IF r.video_plan_id IS NULL AND EXISTS(SELECT 1 FROM public.video_plans WHERE tenant_id=r.tenant_id AND workflow_run_id=r.workflow_run_id) THEN
  RAISE EXCEPTION 'A reviewed video plan supersedes the legacy excerpt request' USING ERRCODE='23514'; END IF;
 IF r.video_plan_id IS NOT NULL THEN
  SELECT * INTO p FROM public.video_plans WHERE tenant_id=r.tenant_id AND id=r.video_plan_id;
  PERFORM private.check_video_plan(p);
  IF p.id IS NULL OR p.status<>'APPROVED' OR p.payload->'script' IS DISTINCT FROM r.script
   OR NOT EXISTS(SELECT 1 FROM public.video_plan_approvals WHERE tenant_id=p.tenant_id AND video_plan_id=p.id AND plan_hash=p.plan_hash AND decision='APPROVE') THEN
   RAISE EXCEPTION 'Exact independently approved video script required' USING ERRCODE='23514'; END IF;
 END IF;
END $$;
CREATE FUNCTION public.start_video_media_run(pid uuid,planhash text,profileid uuid,key text,inputhash text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE p public.video_plans; w public.workflow_runs; profile public.media_profiles; r public.media_runs; approval uuid; wid uuid;
BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF key IS NULL OR length(key) NOT BETWEEN 1 AND 128 OR inputhash IS DISTINCT FROM private.visual_hash(jsonb_build_object('video_plan_id',pid,'plan_hash',planhash,'profile_id',profileid)) THEN
  RAISE EXCEPTION 'Invalid exact video media request' USING ERRCODE='23514'; END IF;
 SELECT workflow_run_id INTO wid FROM public.video_plans WHERE tenant_id=public.context_tenant() AND id=pid;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 IF w.id IS NULL THEN RAISE EXCEPTION 'Video plan not found' USING ERRCODE='P0002'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-create:'||w.tenant_id::text||':'||key,0));
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=w.tenant_id AND idempotency_key=key;
 IF r.id IS NOT NULL THEN
  IF r.input_hash IS DISTINCT FROM inputhash OR r.video_plan_id IS DISTINCT FROM pid THEN RAISE EXCEPTION 'Media idempotency conflict' USING ERRCODE='23505'; END IF; RETURN r.id;
 END IF;
 SELECT * INTO p FROM public.video_plans WHERE tenant_id=w.tenant_id AND id=pid FOR UPDATE;
 PERFORM private.check_video_plan(p);
 IF p.status<>'APPROVED' OR p.plan_hash IS DISTINCT FROM planhash THEN RAISE EXCEPTION 'Exact approved video plan required' USING ERRCODE='23514'; END IF;
 SELECT * INTO profile FROM public.media_profiles WHERE tenant_id=w.tenant_id AND id=profileid AND influencer_id=w.influencer_id;
 SELECT id INTO approval FROM public.approval_records WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id AND asset_version_id=w.asset_version_id AND research_version_id=w.research_version_id AND qa_report_id=w.qa_report_id AND decision='APPROVE';
 r.tenant_id:=w.tenant_id; r.workflow_run_id:=w.id; r.influencer_id:=w.influencer_id; r.asset_version_id:=w.asset_version_id;
 r.research_version_id:=w.research_version_id; r.qa_report_id:=w.qa_report_id; r.content_approval_record_id:=approval;
 r.profile_id:=profile.id; r.visual_config_version_id:=profile.visual_config_version_id; r.video_plan_id:=p.id; r.script:=p.payload->'script';
 PERFORM private.check_media_current(r);
 INSERT INTO public.media_runs(tenant_id,workflow_run_id,influencer_id,asset_version_id,research_version_id,qa_report_id,content_approval_record_id,profile_id,visual_config_version_id,selected_paths,script,script_hash,idempotency_key,input_hash,created_by,correlation_id,video_plan_id)
 VALUES(w.tenant_id,w.id,w.influencer_id,w.asset_version_id,w.research_version_id,w.qa_report_id,approval,profile.id,profile.visual_config_version_id,'[]',r.script,private.visual_hash(r.script),key,inputhash,public.context_principal(),w.correlation_id,p.id) RETURNING * INTO r;
 PERFORM private.audit_media(r,'MEDIA_RUN_CREATED',jsonb_build_object('video_plan_id',p.id,'plan_hash',p.plan_hash)); RETURN r.id;
END $$;

REVOKE ALL ON FUNCTION private.guard_video_plan_history(),private.check_video_parent(public.workflow_runs),private.check_video_plan(public.video_plans),
 private.video_validation(public.video_plans,jsonb,jsonb),private.check_media_current(public.media_runs) FROM PUBLIC,mediaos_runtime;
REVOKE ALL ON FUNCTION public.video_plan_current(uuid),public.start_video_plan(uuid,jsonb,text,text),public.start_video_step(uuid,text,jsonb),public.finish_video_step(uuid,jsonb),
 public.validate_video_plan(uuid,jsonb,jsonb),public.finish_video_plan(uuid,jsonb),public.review_video_plan(uuid,text,text,jsonb,text),public.start_video_media_run(uuid,text,uuid,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.video_plan_current(uuid),public.start_video_plan(uuid,jsonb,text,text),public.start_video_step(uuid,text,jsonb),public.finish_video_step(uuid,jsonb),
 public.validate_video_plan(uuid,jsonb,jsonb),public.finish_video_plan(uuid,jsonb),public.review_video_plan(uuid,text,text,jsonb,text),public.start_video_media_run(uuid,text,uuid,text,text) TO mediaos_runtime;
