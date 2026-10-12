-- Creation intent is an optional, backwards-compatible typed profile extension.
-- No existing profile, cycle, hash, approval, allowance or provider policy is changed.
CREATE OR REPLACE FUNCTION public.organization_profile(iid uuid, mid uuid, expected int, data jsonb) RETURNS uuid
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
 OR data-ARRAY['schema_version','category_ids','audience_segment_ids','geography','topics','creation_mode','preferred_output_format']<>'{}'::jsonb THEN
 RAISE EXCEPTION 'Invalid editorial profile' USING ERRCODE='23514'; END IF;
 IF (data ? 'creation_mode') IS DISTINCT FROM (data ? 'preferred_output_format') THEN
 RAISE EXCEPTION 'Complete creation intent required' USING ERRCODE='23514'; END IF;
 IF data ? 'creation_mode' THEN
 IF jsonb_typeof(data->'creation_mode') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'preferred_output_format') IS DISTINCT FROM 'string'
 OR data->>'creation_mode' NOT IN ('AUTO','CEO') OR data->>'preferred_output_format' NOT IN ('VIDEO','CAROUSEL') THEN
 RAISE EXCEPTION 'Invalid creation intent' USING ERRCODE='23514'; END IF;
 END IF;
 FOREACH k IN ARRAY ARRAY['category_ids','audience_segment_ids','geography','topics'] LOOP
 IF jsonb_typeof(data->k) IS DISTINCT FROM 'array' OR jsonb_array_length(data->k)>20 THEN RAISE EXCEPTION 'Invalid profile choices' USING ERRCODE='23514'; END IF;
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

-- Keep the original deterministic execution policy, exact proposal selection and free-text guard.
CREATE OR REPLACE FUNCTION public.organization_create_cycle(pid uuid, request_key text, data jsonb, correlation uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; prior public.organization_profiles;
 old public.organization_cycles; result uuid; expected int;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL
 OR data IS NULL OR jsonb_typeof(data)<>'object' OR NOT(data ?& ARRAY['influencer_id','topic','lookback_days','max_stories'])
 OR data-ARRAY['influencer_id','topic','lookback_days','max_stories','execution_mode','creation_mode','preferred_output_format','expected_profile_version','topic_selection']<>'{}'::jsonb
 OR (data ? 'execution_mode' AND data->'execution_mode' IS DISTINCT FROM '"DETERMINISTIC"'::jsonb)
 OR jsonb_typeof(data->'influencer_id') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'topic') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'lookback_days') IS DISTINCT FROM 'number'
 OR jsonb_typeof(data->'max_stories') IS DISTINCT FROM 'number'
 OR length(data->>'topic')>150 OR data->>'topic'<>btrim(data->>'topic') OR data->>'topic' ~ '[[:cntrl:]]'
 OR (data->>'lookback_days')::int NOT BETWEEN 1 AND 31 OR (data->>'max_stories')::int NOT BETWEEN 1 AND 10 THEN
 RAISE EXCEPTION 'Invalid research request' USING ERRCODE='23514'; END IF;
 IF (data ? 'creation_mode') IS DISTINCT FROM (data ? 'preferred_output_format')
 OR (data ? 'creation_mode') IS DISTINCT FROM (data ? 'expected_profile_version') THEN
 RAISE EXCEPTION 'Complete requested creation intent required' USING ERRCODE='23514'; END IF;
 IF data ? 'topic_selection' THEN
 IF NOT(data ? 'creation_mode') OR data->'topic_selection' IS DISTINCT FROM '"SUGGESTIONS"'::jsonb
 OR data->>'creation_mode' IS DISTINCT FROM 'CEO' OR data->>'topic' IS DISTINCT FROM '' THEN
 RAISE EXCEPTION 'Explicit CEO suggestions request required' USING ERRCODE='23514'; END IF;
 END IF;
 IF data ? 'creation_mode' THEN
 IF data->'execution_mode' IS DISTINCT FROM '"DETERMINISTIC"'::jsonb
 OR jsonb_typeof(data->'creation_mode') IS DISTINCT FROM 'string'
 OR jsonb_typeof(data->'preferred_output_format') IS DISTINCT FROM 'string'
 OR data->>'creation_mode' NOT IN ('AUTO','CEO') OR data->>'preferred_output_format' NOT IN ('VIDEO','CAROUSEL')
 OR jsonb_typeof(data->'expected_profile_version') IS DISTINCT FROM 'number'
 OR data->>'expected_profile_version' !~ '^[0-9]+$'
 OR (data->>'expected_profile_version')::numeric NOT BETWEEN 0 AND 2147483647
 OR (data->>'creation_mode'='AUTO' AND data->>'topic'<>'')
 OR (data->>'creation_mode'='CEO' AND data->>'topic'='' AND coalesce(data->>'topic_selection','')<>'SUGGESTIONS') THEN
 RAISE EXCEPTION 'Invalid requested creation intent' USING ERRCODE='23514'; END IF;
 END IF;
 -- Use the same profile lock as the application, including direct SQL callers.
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||tenant::text||':'||((data->>'influencer_id')::uuid)::text,0));
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-create:'||tenant::text||':'||request_key,0));
 SELECT * INTO old FROM public.organization_cycles WHERE tenant_id=tenant AND idempotency_key=request_key;
 IF old.id IS NOT NULL THEN
 IF old.input_hash<>private.visual_hash(data) THEN RAISE EXCEPTION 'Research idempotency conflict' USING ERRCODE='23505'; END IF;
 RETURN old.id; END IF;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND id=pid AND influencer_id=(data->>'influencer_id')::uuid;
 IF p.id IS NULL OR EXISTS(SELECT 1 FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=p.influencer_id AND version>p.version) THEN
 RAISE EXCEPTION 'Current profile required' USING ERRCODE='23514'; END IF;
 IF data ? 'creation_mode' THEN
 IF p.payload->>'creation_mode' IS DISTINCT FROM data->>'creation_mode'
 OR p.payload->>'preferred_output_format' IS DISTINCT FROM data->>'preferred_output_format' THEN
 RAISE EXCEPTION 'Current profile creation intent required' USING ERRCODE='23514'; END IF;
 expected:=(data->>'expected_profile_version')::int;
 IF expected<>p.version THEN
 -- Reviewed default adoption may fill previously empty audience/geography and create
 -- exactly one new profile inside the same transaction. It cannot change editorial intent.
 SELECT * INTO prior FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=p.influencer_id AND version=expected;
 IF prior.id IS NULL OR p.version<>expected+1 OR prior.mission_id<>p.mission_id
 OR p.payload-ARRAY['geography','audience_segment_ids'] IS DISTINCT FROM prior.payload-ARRAY['geography','audience_segment_ids']
 OR (prior.payload->'geography'<>'[]'::jsonb AND prior.payload->'geography' IS DISTINCT FROM p.payload->'geography')
 OR (prior.payload->'audience_segment_ids'<>'[]'::jsonb AND prior.payload->'audience_segment_ids' IS DISTINCT FROM p.payload->'audience_segment_ids')
 OR NOT EXISTS(SELECT 1 FROM public.organization_policy_adoptions adoption
 WHERE adoption.tenant_id=tenant AND adoption.influencer_id=p.influencer_id AND adoption.profile_id=p.id
 AND adoption.default_binding_id IS NOT NULL
 AND adoption.xmin::text::bigint=txid_current()) THEN
 RAISE EXCEPTION 'Profile revision conflict' USING ERRCODE='23505'; END IF;
 END IF;
 END IF;
 INSERT INTO public.organization_cycles(tenant_id,influencer_id,profile_id,mission_id,idempotency_key,input_hash,request,correlation_id,created_by)
 VALUES(tenant,p.influencer_id,p.id,p.mission_id,request_key,private.visual_hash(data),data,correlation,public.context_principal()) RETURNING id INTO result;
 INSERT INTO public.organization_audit(tenant_id,cycle_id,actor_id,event) VALUES(tenant,result,public.context_principal(),'QUEUED');
 RETURN result; END $$;
REVOKE ALL ON FUNCTION public.organization_profile(uuid,uuid,int,jsonb),public.organization_create_cycle(uuid,text,jsonb,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.organization_profile(uuid,uuid,int,jsonb),public.organization_create_cycle(uuid,text,jsonb,uuid) TO mediaos_runtime;
