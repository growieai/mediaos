-- Paid submission identity is part of immutable media_jobs.input, hashed before any call.
-- Historical unkeyed submissions are not rewritten or automatically replayed.
-- Polls are observations: their count cannot establish provider failure.
ALTER TABLE public.media_jobs DROP CONSTRAINT media_jobs_attempt_check;
ALTER TABLE public.media_jobs ADD CONSTRAINT media_jobs_attempt_check
 CHECK(attempt>=1 AND (stage='AVATAR_POLL' OR attempt<=90));

CREATE FUNCTION private.media_poll_delay(attempt integer) RETURNS integer
 LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $$
 SELECT least(300,5*power(2,least(greatest(attempt-1,0),6))::integer) $$;
REVOKE ALL ON FUNCTION private.media_poll_delay(integer) FROM PUBLIC,mediaos_runtime;

CREATE OR REPLACE FUNCTION public.reserve_media_job(runid uuid,stage_name text,p jsonb) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE r public.media_runs; profile public.media_profiles; cfg public.visual_config_versions;
 budget public.media_spend_policies; previous public.media_jobs; wid uuid; n int;
 speech jsonb; image jsonb; audio jsonb; avatar jsonb; derived jsonb; expected numeric:=0;
 day_total numeric; run_total numeric; provider_name text; model_name text; skillid uuid; result uuid; submission jsonb; request_payload jsonb; reserved_at timestamptz:=clock_timestamp();
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id INTO wid FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid;
 IF wid IS NULL THEN RAISE EXCEPTION 'Media run not found' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 IF NOT private.media_keys(p,ARRAY['schema_version','script_hash']) OR p->'schema_version' IS DISTINCT FROM '1'::jsonb
 OR p->>'script_hash' IS DISTINCT FROM r.script_hash OR stage_name IS NULL
 OR stage_name NOT IN ('SPEECH','IMAGE_UPLOAD','AUDIO_UPLOAD','AVATAR_SUBMIT','AVATAR_POLL','COMPOSE') THEN
 RAISE EXCEPTION 'Invalid media stage input' USING ERRCODE='23514'; END IF;
 IF r.status IN ('AWAITING_APPROVAL','APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME')
 OR EXISTS(SELECT 1 FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND status IN ('RUNNING','UNKNOWN_OUTCOME')) THEN
 RAISE EXCEPTION 'Media stage is terminal, already running or has an unknown outcome' USING ERRCODE='23514'; END IF;
 PERFORM private.check_media_current(r);
 SELECT * INTO profile FROM public.media_profiles WHERE tenant_id=r.tenant_id AND id=r.profile_id;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=r.tenant_id AND id=r.visual_config_version_id;
 SELECT * INTO previous FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id AND stage=stage_name ORDER BY attempt DESC LIMIT 1;
 n:=coalesce(previous.attempt,0)+1;
 IF (stage_name<>'AVATAR_POLL' AND n>3) OR previous.status='UNKNOWN_OUTCOME'
 OR (previous.status='FAILED' AND (NOT previous.retryable OR previous.retry_at>clock_timestamp()))
 OR (stage_name<>'AVATAR_POLL' AND previous.status='SUCCEEDED') THEN
 RAISE EXCEPTION 'Stage retry limit, cooldown or completed checkpoint prevents execution' USING ERRCODE='23514'; END IF;
 IF (stage_name='SPEECH' AND r.status<>'CREATED')
 OR (stage_name='IMAGE_UPLOAD' AND r.status<>'SPEECH_READY')
 OR (stage_name='AUDIO_UPLOAD' AND r.status<>'IMAGE_READY')
 OR (stage_name='AVATAR_SUBMIT' AND r.status<>'ASSETS_READY')
 OR (stage_name='AVATAR_POLL' AND (r.status<>'AVATAR_PENDING' OR r.next_poll_at>clock_timestamp()))
 OR (stage_name='COMPOSE' AND r.status<>'AVATAR_READY') THEN
 RAISE EXCEPTION 'Media stage does not match current checkpoint or poll cooldown' USING ERRCODE='23514'; END IF;
 speech:=private.media_success(r.id,'SPEECH'); image:=private.media_success(r.id,'IMAGE_UPLOAD');
 audio:=private.media_success(r.id,'AUDIO_UPLOAD'); avatar:=private.media_success(r.id,'AVATAR_SUBMIT');
 provider_name:=CASE WHEN stage_name='SPEECH' THEN 'elevenlabs' WHEN stage_name='COMPOSE' THEN 'deterministic' ELSE 'heygen' END;
 model_name:=CASE WHEN stage_name='SPEECH' THEN profile.payload->>'tts_model' WHEN stage_name='COMPOSE' THEN 'ffmpeg' ELSE 'photo-avatar' END;
 IF stage_name='SPEECH' THEN
 expected:=ceil(length(r.script->>'text')*(profile.payload->>'tts_usd_per_1000_characters')::numeric/1000*1000000)/1000000;
 ELSIF stage_name='AVATAR_SUBMIT' THEN
 IF speech IS NULL OR (speech->>'duration_seconds')::numeric NOT BETWEEN 0.001 AND 300 THEN
 RAISE EXCEPTION 'Measured speech duration required before avatar reservation' USING ERRCODE='23514'; END IF;
 expected:=ceil((speech->>'duration_seconds')::numeric)*(profile.payload->>'avatar_usd_per_second')::numeric;
 END IF;
 -- Pin the exact endpoint/body/key before the first paid submission. A bounded
 -- explicit 429 retry reuses this contract; an ambiguous outcome never reaches here.
 IF stage_name='AVATAR_SUBMIT' THEN
 request_payload:=jsonb_build_object('type','image',
 'image',jsonb_build_object('type','asset_id','asset_id',image->>'asset_id'),
 'audio_asset_id',audio->>'asset_id','resolution','1080p','aspect_ratio','9:16',
 'engine',jsonb_build_object('type','avatar_iv'));
 IF NOT private.media_identifier(image,'asset_id') OR NOT private.media_identifier(audio,'asset_id') THEN
 RAISE EXCEPTION 'Exact uploaded assets required before submission' USING ERRCODE='23514'; END IF;
 IF previous.id IS NULL THEN
 submission:=jsonb_build_object('schema_version',1,'provider','heygen','method','POST','endpoint','/v3/videos',
 'idempotency_key',gen_random_uuid()::text,'payload',request_payload,'request_hash',private.visual_hash(request_payload),
 'first_reserved_at',to_char(reserved_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
 'expires_at',to_char((reserved_at+interval '24 hours') AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));
 ELSE
 submission:=previous.input->'heygen_submission';
 IF NOT private.media_keys(submission,ARRAY['schema_version','provider','method','endpoint','idempotency_key','payload','request_hash','first_reserved_at','expires_at'])
 OR submission->'schema_version' IS DISTINCT FROM '1'::jsonb
 OR submission->>'provider' IS DISTINCT FROM 'heygen' OR submission->>'method' IS DISTINCT FROM 'POST'
 OR submission->>'endpoint' IS DISTINCT FROM '/v3/videos' OR NOT private.media_identifier(submission,'idempotency_key')
 OR submission->'payload' IS DISTINCT FROM request_payload
 OR submission->>'request_hash' IS DISTINCT FROM private.visual_hash(request_payload)
 OR private.media_utc(submission,'first_reserved_at')>reserved_at
 OR private.media_utc(submission,'expires_at')-private.media_utc(submission,'first_reserved_at')<>interval '24 hours'
 OR private.media_utc(submission,'expires_at')<=reserved_at THEN
 RAISE EXCEPTION 'Submission contract is missing, changed or expired; reconcile without replay' USING ERRCODE='23514'; END IF;
 END IF;
 END IF;
 -- Lock even free stages against policy changes only when a reservation is needed.
 -- Every reservation is retained: failure or uncertain provider response is not a refund.
 IF expected>0 THEN
 -- Rate validity is rechecked for each paid reservation, not only when the profile is created.
 IF private.media_utc(profile.payload,'price_checked_at')>clock_timestamp()
 OR private.media_utc(profile.payload,'price_checked_at')<=clock_timestamp()-private.media_price_max_age() THEN
 RAISE EXCEPTION 'Media prices must have been checked within the last 30 days' USING ERRCODE='23514'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('media-spend:'||r.tenant_id::text,0));
 SELECT * INTO budget FROM public.media_spend_policies WHERE tenant_id=r.tenant_id ORDER BY version DESC LIMIT 1;
 IF budget.id IS NULL OR NOT budget.enabled OR budget.expires_at<=clock_timestamp() THEN
 RAISE EXCEPTION 'An enabled unexpired administrator spend policy is required' USING ERRCODE='23514'; END IF;
 SELECT coalesce(sum(expected_max_cost),0) INTO run_total FROM public.media_jobs WHERE tenant_id=r.tenant_id AND media_run_id=r.id;
 SELECT coalesce(sum(expected_max_cost),0) INTO day_total FROM public.media_jobs WHERE tenant_id=r.tenant_id
 AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC';
 IF run_total+expected>budget.per_run_usd OR day_total+expected>budget.per_day_usd THEN
 RAISE EXCEPTION 'Media spend reservation would exceed the configured ceiling' USING ERRCODE='23514'; END IF;
 END IF;
 derived:=jsonb_build_object('schema_version',1,'stage',stage_name,'script_hash',r.script_hash,
 'profile_hash',profile.content_hash,'visual_reference_sha256',cfg.reference_sha256,
 'speech_sha256',speech->>'audio_sha256','image_asset_id',image->>'asset_id',
 'audio_asset_id',audio->>'asset_id','avatar_request_id',avatar->>'request_id');
 IF submission IS NOT NULL THEN derived:=derived||jsonb_build_object('heygen_submission',submission); END IF;
 INSERT INTO public.skill_runs(tenant_id,workflow_run_id,skill_identifier,skill_version,input_schema_version,output_schema_version,
 provider,model,adapter,attempt,step_key,input_hash,status,cost,is_mock)
 VALUES(r.tenant_id,r.workflow_run_id,'media.'||lower(stage_name),'1.0.0',1,1,provider_name,model_name,'speaking-media-v1',n,
 'media.'||lower(stage_name)||':'||r.id||CASE WHEN stage_name='AVATAR_POLL' THEN ':observation:'||n::text ELSE '' END,
 private.visual_hash(derived),'RUNNING',CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,false)
 RETURNING id INTO skillid;
 INSERT INTO public.cost_events(tenant_id,workflow_run_id,skill_run_id,provider,model,input_tokens,output_tokens,cost,currency,price_version)
 VALUES(r.tenant_id,r.workflow_run_id,skillid,provider_name,model_name,0,0,CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,
 'USD',CASE WHEN provider_name='deterministic' THEN 'deterministic-zero-v1' ELSE 'media-profile:'||profile.id::text END);
 INSERT INTO public.media_jobs(tenant_id,media_run_id,workflow_run_id,stage,attempt,provider,input,input_hash,expected_max_cost,
 actual_cost,spend_policy_id,skill_run_id,status)
 VALUES(r.tenant_id,r.id,r.workflow_run_id,stage_name,n,provider_name,derived,private.visual_hash(derived),expected,
 CASE WHEN provider_name='deterministic' THEN 0 ELSE NULL END,budget.id,skillid,'RUNNING') RETURNING id INTO result;
 PERFORM private.audit_media(r,'MEDIA_JOB_RESERVED',jsonb_build_object('media_job_id',result,'skill_run_id',skillid,'stage',stage_name,
 'attempt',n,'expected_max_cost',expected,'spend_policy_id',budget.id));
 RETURN result; END $$;

CREATE OR REPLACE FUNCTION public.finish_media_job(jobid uuid,result jsonb) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE j public.media_jobs; r public.media_runs; wid uuid; runid uuid; profile public.media_profiles;
 cfg public.visual_config_versions; speech jsonb; avatar jsonb; poll jsonb; nextstatus text; prepared_manifest jsonb;
 finished timestamptz:=clock_timestamp(); narration_hash text; newqa jsonb; nextpoll timestamptz;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 SELECT workflow_run_id,media_run_id INTO wid,runid FROM public.media_jobs WHERE tenant_id=public.context_tenant() AND id=jobid;
 IF wid IS NULL THEN RAISE EXCEPTION 'Media job not found' USING ERRCODE='P0002'; END IF;
 PERFORM 1 FROM public.workflow_runs WHERE tenant_id=public.context_tenant() AND id=wid FOR UPDATE;
 SELECT * INTO r FROM public.media_runs WHERE tenant_id=public.context_tenant() AND id=runid FOR UPDATE;
 SELECT * INTO j FROM public.media_jobs WHERE tenant_id=public.context_tenant() AND id=jobid FOR UPDATE;
 IF j.status<>'RUNNING' OR r.status IN ('APPROVED','REJECTED','BLOCKED','FAILED','UNKNOWN_OUTCOME','AWAITING_APPROVAL') THEN
 RAISE EXCEPTION 'Job is not an active media attempt' USING ERRCODE='23514'; END IF;
 PERFORM private.check_media_current(r);
 IF result IS NULL OR jsonb_typeof(result)<>'object' OR result->'schema_version' IS DISTINCT FROM '1'::jsonb
 OR octet_length(result::text)>30000 THEN RAISE EXCEPTION 'Invalid media result envelope' USING ERRCODE='23514'; END IF;
 SELECT * INTO profile FROM public.media_profiles WHERE tenant_id=r.tenant_id AND id=r.profile_id;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=r.tenant_id AND id=r.visual_config_version_id;
 speech:=private.media_success(r.id,'SPEECH'); avatar:=private.media_success(r.id,'AVATAR_SUBMIT');
 poll:=private.media_success(r.id,'AVATAR_POLL');
 narration_hash:=encode(public.digest(r.script->>'text','sha256'),'hex');
 nextstatus:=r.status;
 CASE j.stage
 WHEN 'SPEECH' THEN
 IF r.status<>'CREATED' OR NOT private.media_keys(result,ARRAY['schema_version','provider','model','audio_sha256','audio_size_bytes','alignment_sha256','narration_sha256','duration_seconds','request_id','character_count'])
 OR result->>'provider' IS DISTINCT FROM 'elevenlabs' OR result->>'model' IS DISTINCT FROM profile.payload->>'tts_model'
 OR NOT private.media_digest(result,'audio_sha256') OR NOT private.media_digest(result,'alignment_sha256')
 OR result->>'narration_sha256' IS DISTINCT FROM narration_hash OR NOT private.media_integer(result,'audio_size_bytes',1,50000000)
 OR NOT private.media_duration(result,'duration_seconds')
 OR (result->'request_id'<>'null'::jsonb AND NOT private.media_identifier(result,'request_id'))
 OR (result->'character_count'<>'null'::jsonb AND NOT private.media_integer(result,'character_count',1,100000)) THEN
 RAISE EXCEPTION 'Speech result does not match the exact narration and profile' USING ERRCODE='23514'; END IF;
 nextstatus:='SPEECH_READY';
 WHEN 'IMAGE_UPLOAD','AUDIO_UPLOAD' THEN
 IF NOT private.media_keys(result,ARRAY['schema_version','provider','asset_id','mime_type','size_bytes','sha256'])
 OR result->>'provider' IS DISTINCT FROM 'heygen' OR NOT private.media_identifier(result,'asset_id')
 OR NOT private.media_integer(result,'size_bytes',1,50000000) OR NOT private.media_digest(result,'sha256') THEN
 RAISE EXCEPTION 'Invalid provider asset receipt' USING ERRCODE='23514'; END IF;
 IF j.stage='IMAGE_UPLOAD' THEN
 IF r.status<>'SPEECH_READY' OR result->>'sha256' IS DISTINCT FROM cfg.reference_sha256
 OR jsonb_typeof(result->'mime_type') IS DISTINCT FROM 'string' OR result->>'mime_type' NOT IN ('image/png','image/jpeg') THEN
 RAISE EXCEPTION 'Uploaded image must match the pinned reference' USING ERRCODE='23514'; END IF;
 nextstatus:='IMAGE_READY';
 ELSE
 IF r.status<>'IMAGE_READY' OR result->>'sha256' IS DISTINCT FROM speech->>'audio_sha256'
 OR result->>'mime_type' IS DISTINCT FROM 'audio/mpeg'
 OR result->'size_bytes' IS DISTINCT FROM speech->'audio_size_bytes' THEN
 RAISE EXCEPTION 'Uploaded audio must match the completed speech' USING ERRCODE='23514'; END IF;
 nextstatus:='ASSETS_READY'; END IF;
 WHEN 'AVATAR_SUBMIT' THEN
 IF r.status<>'ASSETS_READY' OR NOT private.media_keys(result,ARRAY['schema_version','provider','request_id','status'])
 OR result->>'provider' IS DISTINCT FROM 'heygen' OR NOT private.media_identifier(result,'request_id')
 OR jsonb_typeof(result->'status') IS DISTINCT FROM 'string' OR result->>'status' NOT IN ('QUEUED','RUNNING') THEN
 RAISE EXCEPTION 'Invalid avatar submission receipt' USING ERRCODE='23514'; END IF;
 nextstatus:='AVATAR_PENDING'; nextpoll:=finished+interval '5 seconds';
 WHEN 'AVATAR_POLL' THEN
 IF r.status<>'AVATAR_PENDING' OR NOT private.media_keys(result,ARRAY['schema_version','provider','request_id','status','output_url','duration_seconds','error_category'])
 OR result->>'provider' IS DISTINCT FROM 'heygen' OR result->>'request_id' IS DISTINCT FROM avatar->>'request_id'
 OR jsonb_typeof(result->'status') IS DISTINCT FROM 'string' OR result->>'status' NOT IN ('QUEUED','RUNNING','COMPLETED','FAILED','BLOCKED','CANCELED')
 OR (result->'duration_seconds'<>'null'::jsonb AND NOT private.media_duration(result,'duration_seconds'))
 OR (result->'error_category'<>'null'::jsonb AND (jsonb_typeof(result->'error_category') IS DISTINCT FROM 'string' OR result->>'error_category' !~ '^[A-Z][A-Z0-9_]{0,79}$')) THEN
 RAISE EXCEPTION 'Avatar poll does not identify the exact submitted request' USING ERRCODE='23514'; END IF;
 IF result->>'status'='COMPLETED' THEN
 IF jsonb_typeof(result->'output_url') IS DISTINCT FROM 'string' OR length(result->>'output_url')>4000
 OR result->>'output_url' !~ '^https://[^/@[:space:]]+(/[^[:space:]]*)?$'
 OR NOT private.media_duration(result,'duration_seconds') OR result->'error_category'<>'null'::jsonb THEN
 RAISE EXCEPTION 'Completed avatar requires bounded HTTPS output and measured duration' USING ERRCODE='23514'; END IF;
 nextstatus:='AVATAR_READY';
 ELSE
 IF result->'output_url'<>'null'::jsonb THEN RAISE EXCEPTION 'Incomplete avatar cannot supply a final video' USING ERRCODE='23514'; END IF;
 IF result->>'status' IN ('FAILED','CANCELED','BLOCKED') THEN
 nextstatus:=CASE WHEN result->>'status'='BLOCKED' THEN 'BLOCKED' ELSE 'FAILED' END;
 ELSE
 -- A pending paid provider job does not become failed because it has been observed often.
 nextpoll:=finished+make_interval(secs=>private.media_poll_delay(j.attempt));
 END IF;
 END IF;
 WHEN 'COMPOSE' THEN
 IF r.status<>'AVATAR_READY' OR NOT private.media_keys(result,ARRAY['schema_version','script_hash','narration_sha256','portrait_sha256','speech_sha256',
 'alignment_sha256','source_video_sha256','video_sha256','video_size_bytes','captions_sha256','caption_text','disclosure',
 'width','height','fps','duration_seconds','audio_present','video_codec','audio_codec','sample_rate','disclosure_burned_in'])
 OR result->>'script_hash' IS DISTINCT FROM r.script_hash OR result->>'narration_sha256' IS DISTINCT FROM narration_hash
 OR result->>'portrait_sha256' IS DISTINCT FROM cfg.reference_sha256 OR result->>'speech_sha256' IS DISTINCT FROM speech->>'audio_sha256'
 OR result->>'alignment_sha256' IS DISTINCT FROM speech->>'alignment_sha256'
 OR NOT private.media_digest(result,'source_video_sha256') OR NOT private.media_digest(result,'video_sha256')
 OR NOT private.media_digest(result,'captions_sha256') OR NOT private.media_integer(result,'video_size_bytes',1,200000000)
 OR result->>'caption_text' IS DISTINCT FROM r.script->>'text' OR result->>'disclosure' IS DISTINCT FROM r.script->>'disclosure'
 OR result->'width' IS DISTINCT FROM '1080'::jsonb OR result->'height' IS DISTINCT FROM '1920'::jsonb
 OR result->'fps' IS DISTINCT FROM '24'::jsonb OR result->'sample_rate' IS DISTINCT FROM '48000'::jsonb
 OR result->'audio_present' IS DISTINCT FROM 'true'::jsonb OR result->'disclosure_burned_in' IS DISTINCT FROM 'true'::jsonb
 OR result->>'video_codec' IS DISTINCT FROM 'h264' OR result->>'audio_codec' IS DISTINCT FROM 'aac'
 OR NOT private.media_duration(result,'duration_seconds') OR poll->>'status' IS DISTINCT FROM 'COMPLETED'
 OR abs((result->>'duration_seconds')::numeric-(speech->>'duration_seconds')::numeric)>0.5 THEN
 RAISE EXCEPTION 'Composed video must match exact speech, portrait, disclosure and technical policy' USING ERRCODE='23514'; END IF;
 prepared_manifest:=result; newqa:=jsonb_build_object('schema_version',1,'status','PASS','findings','[]'::jsonb);
 nextstatus:='AWAITING_APPROVAL';
 ELSE RAISE EXCEPTION 'Invalid media stage' USING ERRCODE='23514';
 END CASE;
 UPDATE public.media_jobs SET status='SUCCEEDED',result=finish_media_job.result,result_hash=private.visual_hash(finish_media_job.result),ended_at=finished
 WHERE tenant_id=j.tenant_id AND id=j.id;
 UPDATE public.skill_runs SET status='SUCCEEDED',output=finish_media_job.result,ended_at=finished,
 latency_ms=greatest(0,extract(epoch FROM finished-started_at)*1000),asset_version_id=r.asset_version_id,research_version_id=r.research_version_id
 WHERE tenant_id=j.tenant_id AND id=j.skill_run_id;
 UPDATE public.media_runs SET status=nextstatus,manifest=prepared_manifest,
 manifest_hash=CASE WHEN prepared_manifest IS NULL THEN NULL ELSE private.visual_hash(prepared_manifest) END,
 qa_result=newqa,next_poll_at=nextpoll,updated_at=finished,
 error_category=CASE WHEN nextstatus IN ('FAILED','BLOCKED') THEN coalesce(result->>'error_category','PROVIDER_TERMINAL') ELSE NULL END,
 ended_at=CASE WHEN nextstatus IN ('AWAITING_APPROVAL','FAILED','BLOCKED') THEN finished ELSE NULL END
 WHERE tenant_id=r.tenant_id AND id=r.id RETURNING * INTO r;
 PERFORM private.audit_media(r,'MEDIA_JOB_COMPLETED',jsonb_build_object('media_job_id',j.id,'skill_run_id',j.skill_run_id,
 'stage',j.stage,'result_hash',private.visual_hash(result)));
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
