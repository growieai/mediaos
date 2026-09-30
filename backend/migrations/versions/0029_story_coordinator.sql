-- A story generation reuses the existing durable cycle and exact proposal binding.
-- Ordinary research requests retain their existing behavior and hash unchanged.
CREATE OR REPLACE FUNCTION public.organization_create_cycle(pid uuid, request_key text, data jsonb, correlation uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; old public.organization_cycles; result uuid;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL
 OR data IS NULL OR jsonb_typeof(data)<>'object' OR NOT(data ?& ARRAY['influencer_id','topic','lookback_days','max_stories'])
 OR data-ARRAY['influencer_id','topic','lookback_days','max_stories','execution_mode']<>'{}'::jsonb
 OR (data ? 'execution_mode' AND data->'execution_mode' IS DISTINCT FROM '"DETERMINISTIC"'::jsonb)
 OR jsonb_typeof(data->'influencer_id') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'topic') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'lookback_days') IS DISTINCT FROM 'number'
 OR jsonb_typeof(data->'max_stories') IS DISTINCT FROM 'number'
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

-- Runtime callers cannot remove the persisted mode, even through a direct SQL write.
CREATE FUNCTION private.organization_cycle_identity() RETURNS trigger
 LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
 BEGIN
 IF (NEW.tenant_id,NEW.influencer_id,NEW.profile_id,NEW.mission_id,NEW.idempotency_key,NEW.input_hash,NEW.request,NEW.correlation_id,NEW.created_by)
 IS DISTINCT FROM (OLD.tenant_id,OLD.influencer_id,OLD.profile_id,OLD.mission_id,OLD.idempotency_key,OLD.input_hash,OLD.request,OLD.correlation_id,OLD.created_by) THEN
 RAISE EXCEPTION 'Research cycle identity is immutable' USING ERRCODE='23514'; END IF;
 RETURN NEW; END $$;
CREATE TRIGGER organization_cycle_identity BEFORE UPDATE ON organization_cycles
 FOR EACH ROW EXECUTE FUNCTION private.organization_cycle_identity();

-- Serialize alternate API entry points too: a free coordinator can pin only one story.
CREATE FUNCTION private.organization_single_story() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE c public.organization_cycles;
 BEGIN
 SELECT cycle.* INTO c FROM public.organization_cycles cycle JOIN public.organization_proposals proposal
 ON proposal.tenant_id=cycle.tenant_id AND proposal.cycle_id=cycle.id
 WHERE proposal.tenant_id=NEW.tenant_id AND proposal.id=NEW.proposal_id;
 IF c.request->>'execution_mode'='DETERMINISTIC' THEN
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-story-selection:'||c.tenant_id::text||':'||c.id::text,0));
 IF EXISTS(SELECT 1 FROM public.organization_proposal_workflows binding JOIN public.organization_proposals proposal
 ON proposal.tenant_id=binding.tenant_id AND proposal.id=binding.proposal_id
 WHERE binding.tenant_id=c.tenant_id AND proposal.cycle_id=c.id AND binding.proposal_id<>NEW.proposal_id) THEN
 RAISE EXCEPTION 'Story generation already selected its exact proposal' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW; END $$;
CREATE TRIGGER organization_single_story BEFORE INSERT ON organization_proposal_workflows
 FOR EACH ROW EXECUTE FUNCTION private.organization_single_story();

-- Defense in depth: a later runtime path cannot reserve a paid text attempt for this workflow.
CREATE FUNCTION private.organization_free_text() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 BEGIN
 IF EXISTS(SELECT 1 FROM public.organization_proposal_workflows binding JOIN public.organization_proposals proposal
 ON proposal.tenant_id=binding.tenant_id AND proposal.id=binding.proposal_id
 JOIN public.organization_cycles cycle ON cycle.tenant_id=proposal.tenant_id AND cycle.id=proposal.cycle_id
 WHERE binding.tenant_id=NEW.tenant_id AND binding.workflow_run_id=NEW.workflow_run_id
 AND cycle.request->>'execution_mode'='DETERMINISTIC') THEN
 RAISE EXCEPTION 'This story requires deterministic text execution' USING ERRCODE='23514'; END IF;
 RETURN NEW; END $$;
CREATE TRIGGER organization_free_text BEFORE INSERT ON text_ai_attempts
 FOR EACH ROW EXECUTE FUNCTION private.organization_free_text();
REVOKE ALL ON FUNCTION private.organization_cycle_identity(),private.organization_single_story(),private.organization_free_text() FROM PUBLIC;
