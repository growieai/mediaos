-- Prospective only: no old workflow is reclassified and no usage is refunded.
ALTER TABLE public.organization_proposal_workflows
 ADD UNIQUE(tenant_id,proposal_id,workflow_run_id);
CREATE TABLE public.workflow_output_purposes (
 tenant_id uuid NOT NULL REFERENCES public.tenants,
 workflow_run_id uuid NOT NULL, proposal_id uuid NOT NULL, cycle_id uuid NOT NULL,
 purpose text NOT NULL CHECK(purpose='VIDEO_OUTLINE'), created_by uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(tenant_id,workflow_run_id),
 FOREIGN KEY(tenant_id,workflow_run_id) REFERENCES public.workflow_runs(tenant_id,id),
 FOREIGN KEY(tenant_id,proposal_id,workflow_run_id)
  REFERENCES public.organization_proposal_workflows(tenant_id,proposal_id,workflow_run_id),
 FOREIGN KEY(tenant_id,cycle_id) REFERENCES public.organization_cycles(tenant_id,id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES public.tenant_memberships(tenant_id,principal_id)
);
ALTER TABLE public.workflow_output_purposes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workflow_output_purposes FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_boundary ON public.workflow_output_purposes
 USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant());
REVOKE ALL ON public.workflow_output_purposes FROM PUBLIC,mediaos_runtime;
GRANT SELECT ON public.workflow_output_purposes TO mediaos_runtime;
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON public.workflow_output_purposes
 FOR EACH ROW EXECUTE FUNCTION public.immutable_record();

CREATE FUNCTION private.is_video_outline(tid uuid,wid uuid) RETURNS boolean
 LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT EXISTS(SELECT 1 FROM public.workflow_output_purposes
  WHERE tenant_id=tid AND workflow_run_id=wid AND purpose='VIDEO_OUTLINE');
$$;

CREATE FUNCTION private.guard_video_outline_purpose() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workflow_runs; p public.organization_proposals;
 c public.organization_cycles; profile public.organization_profiles;
BEGIN
 IF NEW.tenant_id IS DISTINCT FROM public.context_tenant() OR NOT public.has_role('OPERATOR')
  OR NEW.created_by IS DISTINCT FROM public.context_principal() THEN
  RAISE EXCEPTION 'Owned operator video outline required' USING ERRCODE='42501'; END IF;
 SELECT * INTO c FROM public.organization_cycles WHERE tenant_id=NEW.tenant_id AND id=NEW.cycle_id;
 -- Direct SQL callers must take the same profile -> workflow locks as the service.
 IF c.id IS NOT NULL THEN
  PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||NEW.tenant_id::text||':'||c.influencer_id::text,0));
 END IF;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.workflow_run_id FOR UPDATE;
 SELECT * INTO p FROM public.organization_proposals WHERE tenant_id=NEW.tenant_id AND id=NEW.proposal_id;
 SELECT * INTO profile FROM public.organization_profiles WHERE tenant_id=NEW.tenant_id AND id=c.profile_id;
 IF w.id IS NULL OR p.id IS NULL OR c.id IS NULL OR profile.id IS NULL
  OR p.cycle_id IS DISTINCT FROM c.id OR p.status IS DISTINCT FROM 'VERIFIED'
  OR p.expires_at IS NULL OR p.expires_at<=clock_timestamp()
  OR w.state IS DISTINCT FROM 'SOURCE_CAPTURED'
  OR w.created_at<transaction_timestamp()
  OR NOT EXISTS(SELECT 1 FROM public.workflow_runs created WHERE created.tenant_id=w.tenant_id AND created.id=w.id
   AND created.xmin::text::bigint=txid_current()%4294967296)
  -- A SOURCE_CAPTURED update changes workflow xmin. Only the immutable original
  -- insert audit proves creation in this transaction, even with a future timestamp.
  OR NOT EXISTS(SELECT 1 FROM public.audit_events created WHERE created.tenant_id=w.tenant_id AND created.workflow_run_id=w.id
   AND created.event_type='STATE_TRANSITION' AND created.from_state IS NULL AND created.to_state='CREATED'
   AND created.xmin::text::bigint=txid_current()%4294967296)
  OR w.idempotency_key IS DISTINCT FROM 'organization-proposal:'||p.id::text
  OR w.influencer_id IS DISTINCT FROM c.influencer_id OR w.mission_id IS DISTINCT FROM c.mission_id
  OR c.request->>'execution_mode' IS DISTINCT FROM 'DETERMINISTIC'
  OR c.request->>'preferred_output_format' IS DISTINCT FROM 'VIDEO'
  OR coalesce(c.request->>'creation_mode','') NOT IN ('AUTO','CEO')
  OR profile.payload->>'preferred_output_format' IS DISTINCT FROM 'VIDEO'
  OR profile.payload->>'creation_mode' IS DISTINCT FROM c.request->>'creation_mode'
  OR NOT(c.request ? 'expected_profile_version')
  OR (c.request->>'creation_mode'='AUTO' AND c.request->>'topic' IS DISTINCT FROM '')
  OR (c.request->>'creation_mode'='CEO' AND coalesce(c.request->>'topic','')=''
   AND c.request->>'topic_selection' IS DISTINCT FROM 'SUGGESTIONS')
  OR (c.request ? 'topic_selection' AND (c.request->>'topic_selection' IS DISTINCT FROM 'SUGGESTIONS'
   OR c.request->>'creation_mode' IS DISTINCT FROM 'CEO' OR c.request->>'topic' IS DISTINCT FROM ''))
  OR EXISTS(SELECT 1 FROM public.organization_profiles n WHERE n.tenant_id=profile.tenant_id
   AND n.influencer_id=profile.influencer_id AND n.version>profile.version)
  OR EXISTS(SELECT 1 FROM public.skill_runs WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM public.research_packs WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM public.research_pack_versions WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM public.content_briefs WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM public.content_assets WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM public.qa_reports WHERE tenant_id=w.tenant_id AND workflow_run_id=w.id)
  OR EXISTS(SELECT 1 FROM private.billing_usage WHERE tenant_id=w.tenant_id AND operation_id=w.id)
  OR NOT EXISTS(SELECT 1 FROM public.organization_proposal_workflows b WHERE b.tenant_id=NEW.tenant_id
   AND b.proposal_id=p.id AND b.workflow_run_id=w.id)
  OR jsonb_array_length(public.intelligence_findings(w.id))>0 THEN
  RAISE EXCEPTION 'New exact deterministic video outline required before research' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER guard_video_outline_purpose BEFORE INSERT ON public.workflow_output_purposes
 FOR EACH ROW EXECUTE FUNCTION private.guard_video_outline_purpose();

-- Preserve the original binding checks and function OID. Acquire the profile
-- lock before the binding INSERT can take a workflow FK lock, including SQL callers.
CREATE OR REPLACE FUNCTION public.organization_bind_workflow(pid uuid, rid uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_proposals; c public.organization_cycles; r public.workflow_runs; b public.workflow_opportunities;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO p FROM public.organization_proposals WHERE tenant_id=tenant AND id=pid;
 SELECT * INTO c FROM public.organization_cycles WHERE tenant_id=tenant AND id=p.cycle_id;
 IF c.id IS NOT NULL THEN
  PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||tenant::text||':'||c.influencer_id::text,0));
 END IF;
 SELECT * INTO r FROM public.workflow_runs WHERE tenant_id=tenant AND id=rid;
 SELECT * INTO b FROM public.workflow_opportunities WHERE tenant_id=tenant AND workflow_run_id=rid;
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

CREATE FUNCTION private.mark_video_outline_purpose() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE c public.organization_cycles;
BEGIN
 SELECT cycle.* INTO c FROM public.organization_cycles cycle JOIN public.organization_proposals p
  ON p.tenant_id=cycle.tenant_id AND p.cycle_id=cycle.id
  WHERE p.tenant_id=NEW.tenant_id AND p.id=NEW.proposal_id;
 IF c.request->>'preferred_output_format'='VIDEO' AND c.request ? 'creation_mode' THEN
  INSERT INTO public.workflow_output_purposes(tenant_id,workflow_run_id,proposal_id,cycle_id,purpose,created_by)
  VALUES(NEW.tenant_id,NEW.workflow_run_id,NEW.proposal_id,c.id,'VIDEO_OUTLINE',public.context_principal());
  INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
  SELECT NEW.tenant_id,w.id,public.context_principal(),'VIDEO_OUTLINE_BOUND',w.correlation_id,
   jsonb_build_object('purpose','VIDEO_OUTLINE','cycle_id',c.id,'proposal_id',NEW.proposal_id)
   FROM public.workflow_runs w WHERE w.tenant_id=NEW.tenant_id AND w.id=NEW.workflow_run_id;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER mark_video_outline_purpose AFTER INSERT ON public.organization_proposal_workflows
 FOR EACH ROW EXECUTE FUNCTION private.mark_video_outline_purpose();

-- Readiness is checked again at the database boundary. Planning reserves no unit;
-- existing media execution still atomically reserves its own VIDEO operation.
CREATE OR REPLACE FUNCTION private.billing_workflow_guard() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF private.is_video_outline(NEW.tenant_id,NEW.id) THEN
  IF NEW.state IN ('RESEARCHING','CONTENT_GENERATING')
   AND public.video_allowance(NEW.influencer_id)->'can_plan' IS DISTINCT FROM 'true'::jsonb THEN
   RAISE EXCEPTION 'Available video allowance required before outline research' USING ERRCODE='23514'; END IF;
  RETURN NEW;
 END IF;
 IF NEW.state IN ('RESEARCHING','CONTENT_GENERATING') THEN
  PERFORM private.billing_reserve(NEW.tenant_id,NEW.influencer_id,'CAROUSEL',NEW.id);
 ELSIF NEW.state IN ('AWAITING_APPROVAL','APPROVED') THEN
  PERFORM private.billing_finish(NEW.tenant_id,'CAROUSEL',NEW.id,'SETTLED');
 ELSIF NEW.state IN ('BLOCKED','FAILED') THEN
  PERFORM private.billing_finish(NEW.tenant_id,'CAROUSEL',NEW.id,
   CASE WHEN EXISTS(SELECT 1 FROM public.text_ai_attempts WHERE tenant_id=NEW.tenant_id AND workflow_run_id=NEW.id AND status='UNKNOWN_OUTCOME')
   THEN 'UNKNOWN_OUTCOME' ELSE 'RELEASED' END);
 END IF;
 RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION private.billing_sandbox_guard() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE influencer uuid; plan public.video_plans;
BEGIN
 -- Keep the original sandbox prohibition before any purpose-specific exception.
 IF EXISTS(SELECT 1 FROM private.billing_tenants t JOIN private.billing_accounts a ON a.id=t.account_id
  WHERE t.tenant_id=NEW.tenant_id AND a.environment='sandbox') THEN
  IF TG_TABLE_NAME='text_ai_attempts' THEN
   RAISE EXCEPTION 'Sandbox billing cannot authorize paid model execution' USING ERRCODE='42501';
  ELSIF NEW.provider NOT IN ('mock','deterministic') THEN
   RAISE EXCEPTION 'Sandbox billing cannot authorize paid provider execution' USING ERRCODE='42501';
  END IF;
 END IF;
 IF TG_TABLE_NAME='text_ai_attempts' OR (TG_TABLE_NAME='skill_runs' AND to_jsonb(NEW)->>'provider'='openai') THEN
  IF private.is_video_outline(NEW.tenant_id,NEW.workflow_run_id) THEN
   IF TG_TABLE_NAME<>'skill_runs' OR to_jsonb(NEW)->>'skill_identifier' IS DISTINCT FROM 'video.write_script' THEN
    RAISE EXCEPTION 'Video outline cannot invoke a paid carousel writer' USING ERRCODE='23514'; END IF;
   SELECT * INTO plan FROM public.video_plans p WHERE p.tenant_id=NEW.tenant_id
    AND p.workflow_run_id=NEW.workflow_run_id AND NEW.step_key='video:'||p.id::text||':SCRIPT';
   IF plan.id IS NULL OR plan.status IS DISTINCT FROM 'CREATED' OR plan.payload IS NOT NULL
    OR plan.request->'allow_model_spend' IS DISTINCT FROM 'true'::jsonb THEN
    RAISE EXCEPTION 'Exact explicitly authorized video writer required' USING ERRCODE='23514'; END IF;
   PERFORM private.check_video_plan(plan);
   RETURN NEW;
  END IF;
  SELECT influencer_id INTO influencer FROM public.workflow_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.workflow_run_id;
  IF influencer IS NOT NULL THEN PERFORM private.billing_reserve(NEW.tenant_id,influencer,'CAROUSEL',NEW.workflow_run_id); END IF;
 END IF;
 RETURN NEW;
END $$;

-- An unbilled outline is not a carousel deliverable. Every existing render,
-- approval, export, delivery and social path retains the original checks too.
-- Preserve its original function OID so already-resolved callers cannot bypass
-- the added boundary by retaining a renamed legacy helper.
CREATE OR REPLACE FUNCTION private.check_render_lineage(r public.render_runs,require_content_approval boolean) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE w public.workflow_runs; cfg public.visual_config_versions; q public.qa_reports; approval_id uuid;
BEGIN
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=r.workflow_run_id;
 PERFORM 1 FROM public.influencers WHERE tenant_id=w.tenant_id AND id=w.influencer_id FOR UPDATE;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=public.context_tenant() AND id=r.visual_config_version_id;
 SELECT * INTO q FROM public.qa_reports WHERE tenant_id=public.context_tenant() AND id=r.qa_report_id;
 IF r.tenant_id IS DISTINCT FROM public.context_tenant() OR w.id IS NULL OR cfg.id IS NULL
 OR cfg.influencer_id IS DISTINCT FROM w.influencer_id
 OR EXISTS(SELECT 1 FROM public.visual_config_versions newer WHERE newer.tenant_id=cfg.tenant_id
   AND newer.influencer_id=cfg.influencer_id AND newer.version>cfg.version)
 OR w.state NOT IN ('AWAITING_APPROVAL','APPROVED') OR q.status IS DISTINCT FROM 'PASS'
 OR w.asset_version_id IS DISTINCT FROM r.asset_version_id
 OR w.research_version_id IS DISTINCT FROM r.research_version_id
 OR w.qa_report_id IS DISTINCT FROM r.qa_report_id
 OR EXISTS(SELECT 1 FROM public.qa_reports WHERE tenant_id=w.tenant_id AND asset_version_id=r.asset_version_id AND status='BLOCKED')
 OR jsonb_array_length(public.qa_findings(w.id))<>0 THEN
 RAISE EXCEPTION 'Render requires exact current passing content and fresh evidence' USING ERRCODE='23514'; END IF;
 IF require_content_approval THEN
 SELECT id INTO approval_id FROM public.approval_records WHERE tenant_id=w.tenant_id
 AND workflow_run_id=w.id AND asset_version_id=r.asset_version_id AND research_version_id=r.research_version_id
 AND qa_report_id=r.qa_report_id AND decision='APPROVE';
 IF w.state<>'APPROVED' OR approval_id IS NULL THEN
 RAISE EXCEPTION 'Exact immutable content approval required' USING ERRCODE='23514'; END IF;
 END IF;
 IF private.is_video_outline(r.tenant_id,r.workflow_run_id) THEN
  RAISE EXCEPTION 'Private video outline cannot be rendered, approved or exported as a carousel' USING ERRCODE='23514'; END IF;
 RETURN approval_id;
END $$;
REVOKE ALL ON FUNCTION private.is_video_outline(uuid,uuid),private.guard_video_outline_purpose(),
 private.mark_video_outline_purpose(),private.billing_workflow_guard(),private.billing_sandbox_guard(),
 private.check_render_lineage(public.render_runs,boolean)
 FROM PUBLIC,mediaos_runtime;
