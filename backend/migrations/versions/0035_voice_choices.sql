-- A browser/operator chooses an opaque option. Provider IDs, reviewed prices and
-- existing previews are maintenance-owned data, never supplied by that browser.
CREATE TABLE voice_catalog_versions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 version integer NOT NULL CHECK(version>0), schema_version integer NOT NULL CHECK(schema_version=1),
 observed_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
 source_reference text NOT NULL CHECK(length(source_reference) BETWEEN 1 AND 1000),
 content_hash text NOT NULL CHECK(content_hash ~ '^[0-9a-f]{64}$'),
 maintenance_reason text NOT NULL CHECK(length(btrim(maintenance_reason)) BETWEEN 10 AND 1000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(tenant_id,id), UNIQUE(tenant_id,version),
 CHECK(expires_at>observed_at AND expires_at<=observed_at+interval '7 days')
);
CREATE TABLE voice_catalog_entries (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 catalog_version_id uuid NOT NULL, voice_key text NOT NULL CHECK(voice_key ~ '^[0-9a-f]{64}$'),
 language text NOT NULL CHECK(language ~ '^[a-z]{2,3}$'), label text NOT NULL CHECK(length(btrim(label)) BETWEEN 1 AND 200),
 metadata jsonb NOT NULL CHECK(jsonb_typeof(metadata)='object'),
 profile jsonb NOT NULL CHECK(jsonb_typeof(profile)='object'),
 enabled boolean NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,catalog_version_id,voice_key),
 FOREIGN KEY(tenant_id,catalog_version_id) REFERENCES voice_catalog_versions(tenant_id,id)
);
ALTER TABLE media_profiles ADD COLUMN voice_catalog_version_id uuid;
ALTER TABLE media_profiles ADD COLUMN voice_catalog_key text;
ALTER TABLE media_profiles ADD COLUMN character_config_version_id uuid;
ALTER TABLE media_profiles ADD CONSTRAINT curated_profile_pair CHECK(
 (voice_catalog_version_id IS NULL AND voice_catalog_key IS NULL AND character_config_version_id IS NULL)
 OR (voice_catalog_version_id IS NOT NULL AND voice_catalog_key IS NOT NULL AND character_config_version_id IS NOT NULL));
ALTER TABLE media_profiles ADD FOREIGN KEY(tenant_id,voice_catalog_version_id,voice_catalog_key)
 REFERENCES voice_catalog_entries(tenant_id,catalog_version_id,voice_key);
ALTER TABLE media_profiles ADD FOREIGN KEY(tenant_id,character_config_version_id,influencer_id)
 REFERENCES character_config_versions(tenant_id,id,influencer_id);

CREATE TABLE voice_selection_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, profile_id uuid NOT NULL, visual_config_version_id uuid NOT NULL,
 character_config_version_id uuid NOT NULL, catalog_version_id uuid NOT NULL, voice_key text NOT NULL,
 actor_id uuid NOT NULL, skill_identifier text NOT NULL DEFAULT 'voice.recommend',
 skill_version text NOT NULL DEFAULT 'voice-metadata-shortlist-v1', provider text NOT NULL DEFAULT 'deterministic' CHECK(provider='deterministic'),
 cost numeric NOT NULL DEFAULT 0 CHECK(cost=0), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,profile_id),
 FOREIGN KEY(tenant_id,profile_id,influencer_id,visual_config_version_id)
 REFERENCES media_profiles(tenant_id,id,influencer_id,visual_config_version_id),
 FOREIGN KEY(tenant_id,character_config_version_id,influencer_id) REFERENCES character_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,catalog_version_id,voice_key) REFERENCES voice_catalog_entries(tenant_id,catalog_version_id,voice_key),
 FOREIGN KEY(tenant_id,actor_id) REFERENCES tenant_memberships(tenant_id,principal_id)
);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['voice_catalog_versions','voice_catalog_entries','voice_selection_events'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY tenant_boundary ON %I USING(tenant_id=public.context_tenant()) WITH CHECK(tenant_id=public.context_tenant())',t);
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION immutable_record()',t);
 EXECUTE format('REVOKE ALL ON %I FROM PUBLIC,mediaos_runtime',t);
 EXECUTE format('GRANT SELECT ON %I TO mediaos_runtime',t);
 END LOOP;
 END $$;

CREATE FUNCTION private.curated_voice_current(influencer uuid,visual uuid,character_id uuid) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 BEGIN
 PERFORM 1 FROM public.influencers WHERE tenant_id=public.context_tenant() AND id=influencer FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Influencer not found' USING ERRCODE='P0002'; END IF;
 IF character_id IS DISTINCT FROM (SELECT character_config_version_id FROM public.influencer_versions
 WHERE tenant_id=public.context_tenant() AND influencer_id=influencer ORDER BY version DESC LIMIT 1)
 OR visual IS DISTINCT FROM (SELECT id FROM public.visual_config_versions
 WHERE tenant_id=public.context_tenant() AND influencer_id=influencer ORDER BY version DESC LIMIT 1)
 OR NOT EXISTS(SELECT 1 FROM public.visual_config_versions WHERE tenant_id=public.context_tenant()
 AND id=visual AND influencer_id=influencer AND reference_sha256 IS NOT NULL) THEN
 RAISE EXCEPTION 'Current character_id and visual reference required' USING ERRCODE='23514'; END IF;
 END $$;

-- The commercial-price guard allows only the exact maintenance-owned catalogue
-- payload, including prices; this does not open arbitrary profile writes.
CREATE FUNCTION private.voice_language_code(value text) RETURNS text
 LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $$
 SELECT CASE lower(value)
 WHEN 'english' THEN 'en' WHEN 'spanish' THEN 'es' WHEN 'french' THEN 'fr'
 WHEN 'german' THEN 'de' WHEN 'italian' THEN 'it' WHEN 'portuguese' THEN 'pt'
 WHEN 'hindi' THEN 'hi'
 ELSE CASE WHEN lower(value) ~ '^[a-z]{2,3}(-[a-z0-9]{2,8}){0,3}$'
 THEN split_part(lower(value),'-',1) ELSE NULL END END $$;
REVOKE ALL ON FUNCTION private.voice_language_code(text) FROM PUBLIC;
CREATE FUNCTION private.curated_voice_valid(p public.media_profiles) RETURNS boolean
 LANGUAGE sql SECURITY DEFINER STABLE SET search_path=pg_catalog,public AS $$
 SELECT p.voice_catalog_version_id IS NOT NULL AND EXISTS(
 SELECT 1 FROM public.voice_catalog_entries e JOIN public.voice_catalog_versions c
 ON c.tenant_id=e.tenant_id AND c.id=e.catalog_version_id
 JOIN public.character_config_versions cfg ON cfg.tenant_id=p.tenant_id AND cfg.id=p.character_config_version_id AND cfg.influencer_id=p.influencer_id
 WHERE e.tenant_id=p.tenant_id AND e.catalog_version_id=p.voice_catalog_version_id AND e.voice_key=p.voice_catalog_key
 AND e.enabled AND e.profile=p.payload
 AND (e.language=lower(split_part(cfg.payload->>'language','-',1)) OR EXISTS(
 SELECT 1 FROM jsonb_array_elements(e.metadata->'verified_languages') AS verified(value)
 WHERE private.voice_language_code(verified.value->>'language')=lower(split_part(cfg.payload->>'language','-',1))
 AND verified.value->>'model_id'=e.profile->>'tts_model'))
 AND (e.metadata->>'disable_at_unix' IS NULL OR (e.metadata->>'disable_at_unix')::bigint>extract(epoch FROM clock_timestamp()))
 AND c.observed_at<=clock_timestamp() AND c.expires_at>clock_timestamp()
 AND NOT EXISTS(SELECT 1 FROM public.voice_catalog_versions newer WHERE newer.tenant_id=c.tenant_id AND newer.version>c.version)
 AND (e.profile->>'price_checked_at')::timestamptz BETWEEN clock_timestamp()-interval '30 days' AND clock_timestamp()) $$;
CREATE OR REPLACE FUNCTION private.billing_platform_policy_guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,public AS $$
 BEGIN
 IF session_user='mediaos_runtime' AND EXISTS(SELECT 1 FROM private.billing_tenants t
 JOIN private.billing_accounts a ON a.id=t.account_id WHERE t.tenant_id=NEW.tenant_id AND NOT a.owner_exempt) THEN
 IF TG_TABLE_NAME='media_profiles' THEN
 IF private.curated_voice_valid(NEW) THEN RETURN NEW; END IF;
 END IF;
 RAISE EXCEPTION 'Platform-maintained provider policy required' USING ERRCODE='42501'; END IF;
 RETURN NEW;
 END $$;

CREATE FUNCTION public.select_curated_voice(influencer uuid,visual uuid,character_id uuid,catalog uuid,option_key text) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE e public.voice_catalog_entries; p public.media_profiles; result uuid; n integer; checked timestamptz;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 PERFORM private.curated_voice_current(influencer,visual,character_id);
 SELECT * INTO e FROM public.voice_catalog_entries WHERE tenant_id=public.context_tenant()
 AND catalog_version_id=catalog AND voice_key=option_key AND enabled;
 IF e.id IS NULL THEN RAISE EXCEPTION 'Voice option not found' USING ERRCODE='P0002'; END IF;
 -- Re-use the existing strict profile payload contract for catalogue imports.
 IF NOT private.media_keys(e.profile,ARRAY['schema_version','voice_id','tts_model','presenter_provider','tts_usd_per_1000_characters','avatar_usd_per_second','price_reference','price_checked_at'])
 OR e.profile->'schema_version' IS DISTINCT FROM '1'::jsonb OR e.profile->>'voice_id' !~ '^[A-Za-z0-9_-]{1,128}$'
 OR e.profile->>'tts_model' NOT IN ('eleven_multilingual_v2','eleven_v3') OR e.profile->>'presenter_provider' IS DISTINCT FROM 'heygen'
 OR length(btrim(e.profile->>'price_reference')) NOT BETWEEN 1 AND 1000 THEN
 RAISE EXCEPTION 'Reviewed media profile required' USING ERRCODE='23514'; END IF;
 PERFORM private.media_decimal(e.profile,'tts_usd_per_1000_characters',1000);
 PERFORM private.media_decimal(e.profile,'avatar_usd_per_second',1000);
 checked:=private.media_utc(e.profile,'price_checked_at');
 p.tenant_id:=public.context_tenant(); p.influencer_id:=influencer; p.visual_config_version_id:=visual;
 p.character_config_version_id:=character_id; p.voice_catalog_version_id:=catalog; p.voice_catalog_key:=option_key; p.payload:=e.profile;
 IF NOT private.curated_voice_valid(p) THEN RAISE EXCEPTION 'Current owned reviewed voice required' USING ERRCODE='23514'; END IF;
 SELECT id INTO result FROM public.media_profiles WHERE tenant_id=p.tenant_id AND influencer_id=influencer
 AND visual_config_version_id=visual AND character_config_version_id=character_id AND voice_catalog_version_id=catalog AND voice_catalog_key=option_key
 AND version=(SELECT max(version) FROM public.media_profiles WHERE tenant_id=p.tenant_id AND influencer_id=influencer);
 IF result IS NOT NULL THEN RETURN result; END IF;
 SELECT coalesce(max(version),0)+1 INTO n FROM public.media_profiles WHERE tenant_id=p.tenant_id AND influencer_id=influencer;
 INSERT INTO public.media_profiles(tenant_id,influencer_id,visual_config_version_id,character_config_version_id,voice_catalog_version_id,voice_catalog_key,
 version,schema_version,payload,content_hash,created_by)
 VALUES(p.tenant_id,influencer,visual,character_id,catalog,option_key,n,1,e.profile,private.visual_hash(e.profile),public.context_principal()) RETURNING id INTO result;
 INSERT INTO public.voice_selection_events(tenant_id,influencer_id,profile_id,visual_config_version_id,character_config_version_id,catalog_version_id,voice_key,actor_id)
 VALUES(p.tenant_id,influencer,result,visual,character_id,catalog,option_key,public.context_principal());
 RETURN result;
 END $$;

CREATE FUNCTION private.guard_curated_media() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE p public.media_profiles;
 BEGIN
 SELECT * INTO p FROM public.media_profiles WHERE tenant_id=NEW.tenant_id AND id=NEW.profile_id;
 IF p.voice_catalog_version_id IS NOT NULL THEN
 PERFORM private.curated_voice_current(p.influencer_id,p.visual_config_version_id,p.character_config_version_id);
 -- Existing jobs retain their exact historical rate card. New requests require
 -- an unexpired approved catalogue; refreshing it never changes old artifacts.
 IF NOT private.curated_voice_valid(p) THEN RAISE EXCEPTION 'Refresh voice selection before new media' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
 END $$;
CREATE TRIGGER curated_voice_request_guard BEFORE INSERT ON media_runs FOR EACH ROW EXECUTE FUNCTION private.guard_curated_media();
CREATE FUNCTION private.guard_curated_job() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE p public.media_profiles;
 BEGIN
 SELECT profile.* INTO p FROM public.media_runs r JOIN public.media_profiles profile
 ON profile.tenant_id=r.tenant_id AND profile.id=r.profile_id WHERE r.tenant_id=NEW.tenant_id AND r.id=NEW.media_run_id;
 IF p.voice_catalog_version_id IS NOT NULL THEN
 PERFORM private.curated_voice_current(p.influencer_id,p.visual_config_version_id,p.character_config_version_id);
 END IF;
 RETURN NEW;
 END $$;
CREATE TRIGGER curated_voice_job_guard BEFORE INSERT ON media_jobs FOR EACH ROW EXECUTE FUNCTION private.guard_curated_job();
REVOKE ALL ON FUNCTION public.select_curated_voice(uuid,uuid,uuid,uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.select_curated_voice(uuid,uuid,uuid,uuid,text) TO mediaos_runtime;
REVOKE ALL ON FUNCTION private.curated_voice_current(uuid,uuid,uuid),private.curated_voice_valid(public.media_profiles),private.guard_curated_media(),private.guard_curated_job() FROM PUBLIC;
