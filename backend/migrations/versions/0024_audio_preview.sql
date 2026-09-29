-- Preview is not approval: reuse current source/content/profile lineage checks,
-- while keeping finished-video QA and approval requirements unchanged.
CREATE FUNCTION public.check_media_audio_access(runid uuid) RETURNS jsonb
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE r public.media_runs; wid uuid; speech public.media_jobs;
 BEGIN
 IF public.context_principal() IS NULL THEN
 RAISE EXCEPTION 'Authenticated media access required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id INTO wid FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 IF wid IS NULL THEN RAISE EXCEPTION 'Media run not found' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 IF r.status NOT IN ('SPEECH_READY','IMAGE_READY','ASSETS_READY','AVATAR_PENDING','AVATAR_READY','AWAITING_APPROVAL','APPROVED') THEN
 RAISE EXCEPTION 'A successful current speech checkpoint is required' USING ERRCODE='23514'; END IF;
 PERFORM private.check_media_current(r);
 SELECT * INTO speech FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id
 AND stage='SPEECH' AND status='SUCCEEDED' ORDER BY attempt DESC LIMIT 1;
 IF speech.id IS NULL OR speech.result_hash IS DISTINCT FROM private.visual_hash(speech.result)
 OR coalesce(speech.result->>'audio_sha256','') !~ '^[0-9a-f]{64}$' THEN
 RAISE EXCEPTION 'A valid saved speech result is required' USING ERRCODE='23514'; END IF;
 RETURN speech.result;
 END $$;

REVOKE ALL ON FUNCTION public.check_media_audio_access(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.check_media_audio_access(uuid) TO mediaos_runtime;
