-- Normalization changes create new immutable source rows from the same original raw capture.
-- Existing source bytes, evidence, hashes, attestations and approvals are preserved.
ALTER TABLE source_snapshots ADD COLUMN normalization_revision integer NOT NULL DEFAULT 1;
ALTER TABLE source_snapshots ADD CONSTRAINT source_normalization_revision_bounded
 CHECK(normalization_revision BETWEEN 1 AND 1000);
ALTER TABLE source_snapshots ADD CONSTRAINT source_normalization_revision_representation
 CHECK(representation='NORMALIZED' OR normalization_revision=1);
DROP INDEX ingested_snapshot_once;
CREATE UNIQUE INDEX ingested_snapshot_once
 ON source_snapshots(tenant_id,raw_document_id,representation,normalization_revision)
 WHERE workflow_run_id IS NULL;

-- Only the first guarded workflow-source linkage may inherit an original revision.
-- The runtime still has no UPDATE or DELETE permission on source_snapshots.
CREATE FUNCTION private.guard_source_normalization_revision() RETURNS trigger
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE parent public.source_snapshots; run public.workflow_runs;
 BEGIN
 IF NEW.normalization_revision IS NOT DISTINCT FROM OLD.normalization_revision THEN RETURN NEW; END IF;
 SELECT * INTO parent FROM public.source_snapshots WHERE tenant_id=NEW.tenant_id AND id=NEW.parent_snapshot_id;
 SELECT * INTO run FROM public.workflow_runs WHERE tenant_id=NEW.tenant_id AND id=NEW.workflow_run_id;
 IF NOT public.has_role('OPERATOR') OR NEW.tenant_id IS DISTINCT FROM public.context_tenant()
 OR OLD.workflow_run_id IS NULL OR OLD.workflow_run_id IS DISTINCT FROM NEW.workflow_run_id
 OR OLD.representation<>'MANUAL' OR OLD.parent_snapshot_id IS NOT NULL OR OLD.normalization_revision<>1
 OR NEW.representation<>'NORMALIZED' OR parent.id IS NULL OR parent.workflow_run_id IS NOT NULL
 OR parent.representation<>'NORMALIZED' OR NEW.normalization_revision<>parent.normalization_revision
 OR NEW.raw_document_id IS DISTINCT FROM parent.raw_document_id
 OR NEW.source_definition_id IS DISTINCT FROM parent.source_definition_id
 OR NEW.checksum IS DISTINCT FROM parent.checksum OR NEW.evidence_input IS DISTINCT FROM parent.evidence_input
 OR run.id IS NULL OR run.state<>'SOURCE_CAPTURED'
 OR NOT EXISTS(SELECT 1 FROM public.workflow_opportunities binding
 WHERE binding.tenant_id=NEW.tenant_id AND binding.workflow_run_id=NEW.workflow_run_id AND binding.source_snapshot_id=parent.id) THEN
 RAISE EXCEPTION 'Source normalization revision is immutable' USING ERRCODE='23514'; END IF;
 RETURN NEW; END $$;
REVOKE ALL ON FUNCTION private.guard_source_normalization_revision() FROM PUBLIC;
CREATE TRIGGER normalization_revision_immutable BEFORE UPDATE OF normalization_revision ON source_snapshots
 FOR EACH ROW EXECUTE FUNCTION private.guard_source_normalization_revision();

CREATE OR REPLACE FUNCTION public.bind_opportunity_run(rid uuid, vid uuid, sid uuid, eid uuid, audience uuid, context jsonb) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
 DECLARE r public.workflow_runs; v public.opportunity_versions; o public.opportunities;
 original public.source_snapshots; copy public.source_snapshots; e public.editorial_decisions; score public.relevance_scores;
 policy public.mission_editorial_policies; fresh_until timestamptz;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT * INTO r FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=rid FOR UPDATE;
 SELECT * INTO v FROM public.opportunity_versions WHERE tenant_id=r.tenant_id AND id=vid;
 SELECT * INTO o FROM public.opportunities WHERE tenant_id=r.tenant_id AND id=v.opportunity_id FOR UPDATE;
 SELECT * INTO original FROM public.source_snapshots WHERE tenant_id=r.tenant_id AND id=sid;
 SELECT * INTO copy FROM public.source_snapshots WHERE tenant_id=r.tenant_id AND id=r.source_snapshot_id FOR UPDATE;
 SELECT * INTO e FROM public.editorial_decisions WHERE tenant_id=r.tenant_id AND id=eid;
 SELECT * INTO score FROM public.relevance_scores WHERE tenant_id=r.tenant_id AND id=e.relevance_score_id;
 SELECT * INTO policy FROM public.mission_editorial_policies WHERE tenant_id=r.tenant_id AND mission_id=r.mission_id ORDER BY version DESC LIMIT 1;
 SELECT min(coalesce((SELECT max(ob.fetched_at) FROM public.source_observations ob WHERE ob.tenant_id=s.tenant_id AND ob.raw_document_id=s.raw_document_id AND NOT ob.is_fixture),s.captured_at))
 + make_interval(hours=>(policy.payload->>'freshness_hours')::int) INTO fresh_until
 FROM public.source_snapshots s WHERE s.tenant_id=r.tenant_id AND v.payload->'source_hashes' ? s.id::text;
 IF r.id IS NULL OR r.state<>'SOURCE_CAPTURED' OR v.id IS NULL OR o.current_version_id<>vid OR original.id IS NULL OR original.workflow_run_id IS NOT NULL
 OR copy.checksum IS DISTINCT FROM original.checksum OR copy.canonical_url IS DISTINCT FROM original.canonical_url
 OR copy.is_fixture IS DISTINCT FROM original.is_fixture OR copy.evidence_input IS DISTINCT FROM original.evidence_input
 OR copy.verification_status<>'UNVERIFIED' OR e.id IS NULL OR e.decision<>'CREATE_CONTENT'
 OR score.opportunity_version_id<>vid OR score.mission_id<>r.mission_id OR score.audience_segment_id<>audience OR score.expires_at<=now()
 OR policy.id IS NULL OR score.policy_id<>policy.id OR fresh_until IS NULL OR fresh_until<=now()
 OR NOT EXISTS(SELECT 1 FROM public.source_links WHERE tenant_id=r.tenant_id AND opportunity_id=o.id AND source_snapshot_id=sid) THEN
 RAISE EXCEPTION 'Opportunity workflow lineage rejected' USING ERRCODE='23514'; END IF;
 INSERT INTO public.workflow_opportunities(tenant_id,workflow_run_id,opportunity_id,opportunity_version_id,source_snapshot_id,editorial_decision_id,audience_segment_id,expires_at,research_context)
 VALUES(r.tenant_id,rid,o.id,vid,sid,eid,audience,least(score.expires_at,fresh_until),context);
 UPDATE public.source_snapshots SET raw_document_id=original.raw_document_id,source_definition_id=original.source_definition_id,parent_snapshot_id=original.id,representation='NORMALIZED',normalization_revision=original.normalization_revision,
 verification_status=original.verification_status,verified_by=original.verified_by,verified_at=original.verified_at,
 verification_comment='Linked immutable official snapshot '||original.id WHERE id=copy.id;
 INSERT INTO public.audit_events(tenant_id,workflow_run_id,actor_id,event_type,correlation_id,details)
 VALUES(r.tenant_id,rid,public.context_principal(),'OPPORTUNITY_LINKED',r.correlation_id,jsonb_build_object('opportunity_version_id',vid,'source_snapshot_id',sid,'editorial_decision_id',eid));
 END $$;
