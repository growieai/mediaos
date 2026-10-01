-- Presentation is an explicit fictional-character design choice. Never infer it
-- from a name, country, ethnicity, portrait, persona or a provider's voice name.
ALTER TABLE studio_creations ADD CONSTRAINT studio_character_presentation_known CHECK(
 NOT(payload ? 'character_presentation') OR (jsonb_typeof(payload->'character_presentation')='string'
 AND payload->>'character_presentation' IN ('MASCULINE','FEMININE','NEUTRAL')));
ALTER TABLE character_config_versions ADD CONSTRAINT character_presentation_known CHECK(
 NOT(payload ? 'character_presentation') OR payload->'character_presentation'='null'::jsonb
 OR (jsonb_typeof(payload->'character_presentation')='string'
 AND payload->>'character_presentation' IN ('MASCULINE','FEMININE','NEUTRAL')));
ALTER TABLE voice_selection_events ALTER COLUMN skill_version SET DEFAULT 'voice-metadata-shortlist-v2';

CREATE OR REPLACE FUNCTION public.studio_create_influencer(request_key text, request_payload jsonb, correlation uuid)
 RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); actor uuid:=public.context_principal();
 existing public.studio_creations; category public.studio_categories;
 iid uuid:=gen_random_uuid(); mid uuid:=gen_random_uuid(); cid uuid:=gen_random_uuid();
 vid uuid:=gen_random_uuid(); visual_id uuid:=gen_random_uuid(); config jsonb; visual jsonb;
 disclosure text; headline text; cta text; item jsonb; label text; tone_label text;
 BEGIN
 IF NOT public.has_role('OPERATOR') OR tenant IS NULL OR actor IS NULL THEN
   RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF request_key IS NULL OR length(request_key) NOT BETWEEN 1 AND 128 OR correlation IS NULL
 OR request_payload IS NULL OR jsonb_typeof(request_payload)<>'object'
 OR NOT(request_payload ?& ARRAY['name','category_id','language','tone','audience','objective'])
 OR request_payload-ARRAY['name','category_id','language','tone','audience','objective','target_country','character_direction','character_presentation']<>'{}'::jsonb THEN
   RAISE EXCEPTION 'Invalid studio input' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'target_country' AND (jsonb_typeof(request_payload->'target_country')<>'string'
 OR NOT private.studio_country_valid(request_payload->>'target_country')) THEN
 RAISE EXCEPTION 'Invalid target country' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'character_direction' AND (jsonb_typeof(request_payload->'character_direction')<>'string'
 OR length(request_payload->>'character_direction') NOT BETWEEN 1 AND 500
 OR request_payload->>'character_direction'<>btrim(request_payload->>'character_direction')
 OR request_payload->>'character_direction' ~ '[[:cntrl:]]') THEN
 RAISE EXCEPTION 'Invalid character direction' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'character_presentation' AND (jsonb_typeof(request_payload->'character_presentation')<>'string'
 OR request_payload->>'character_presentation' NOT IN ('MASCULINE','FEMININE','NEUTRAL')) THEN
 RAISE EXCEPTION 'Invalid character presentation' USING ERRCODE='23514'; END IF;
 FOREACH label IN ARRAY ARRAY['name','category_id','language','tone','objective'] LOOP
   IF jsonb_typeof(request_payload->label)<>'string'
   OR length(request_payload->>label) NOT BETWEEN 1 AND (CASE WHEN label='objective' THEN 500 ELSE 100 END)
   OR request_payload->>label<>btrim(request_payload->>label)
   OR request_payload->>label ~ '[[:cntrl:]]' THEN
     RAISE EXCEPTION 'Invalid studio text' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF request_payload->>'language' NOT IN ('en','es') OR request_payload->>'tone' NOT IN ('CLEAR','WARM','BOLD')
 OR jsonb_typeof(request_payload->'audience')<>'array' THEN
   RAISE EXCEPTION 'Invalid studio options' USING ERRCODE='23514'; END IF;
 IF jsonb_array_length(request_payload->'audience') NOT BETWEEN 1 AND 8 THEN
   RAISE EXCEPTION 'Invalid audience size' USING ERRCODE='23514'; END IF;
 FOR item IN SELECT value FROM jsonb_array_elements(request_payload->'audience') LOOP
   label:=item#>>'{}';
   IF jsonb_typeof(item)<>'string' OR length(label) NOT BETWEEN 1 AND 100
   OR label<>btrim(label) OR label ~ '[[:cntrl:]]' THEN
     RAISE EXCEPTION 'Invalid audience label' USING ERRCODE='23514'; END IF;
 END LOOP;
 IF (SELECT count(DISTINCT value) FROM jsonb_array_elements(request_payload->'audience'))
    <>jsonb_array_length(request_payload->'audience') THEN
   RAISE EXCEPTION 'Duplicate audience label' USING ERRCODE='23514'; END IF;
 -- One lock covers first writer and replay; independent tenants can reuse a key.
 PERFORM pg_advisory_xact_lock(hashtextextended('studio-create:'||tenant::text||':'||request_key,0));
 SELECT * INTO existing FROM public.studio_creations
 WHERE tenant_id=tenant AND idempotency_key=request_key;
 IF existing.id IS NOT NULL THEN
   IF existing.input_hash<>private.visual_hash(request_payload) THEN
     RAISE EXCEPTION 'Studio idempotency conflict' USING ERRCODE='23505'; END IF;
   RETURN existing.influencer_id;
 END IF;
 SELECT * INTO category FROM public.studio_categories
 WHERE id=request_payload->>'category_id' AND enabled;
 IF category.id IS NULL THEN RAISE EXCEPTION 'Category unavailable' USING ERRCODE='23514'; END IF;
 IF request_payload->>'language'='es' THEN
   disclosure:='Creador virtual generado con IA.';
   headline:='Mira los detalles'; cta:='Consulta la fuente y guarda esta publicación.';
   tone_label:=CASE request_payload->>'tone' WHEN 'CLEAR' THEN 'Claro y directo'
     WHEN 'WARM' THEN 'Cercano y atento' ELSE 'Enérgico y conciso' END;
 ELSE
   disclosure:='AI-generated virtual creator.';
   headline:='Take a closer look'; cta:='Read the source and save this post.';
   tone_label:=CASE request_payload->>'tone' WHEN 'CLEAR' THEN 'Clear and direct'
     WHEN 'WARM' THEN 'Warm and thoughtful' ELSE 'Bold and concise' END;
 END IF;
 config:=jsonb_build_object(
   'schema_version',1,'persona','An openly disclosed virtual creator. Never impersonate a real person.',
   'voice',tone_label,'visual_policy','Use only the current human-reviewed, tenant-owned character reference when available. Preserve that approved identity across content and angles. Never impersonate a real person; no configured reference means appearance is pending.' ||
     CASE WHEN request_payload ? 'character_direction' THEN ' Character direction for future generation: ' || (request_payload->>'character_direction') ELSE '' END,
   'brand_policy','No implied brand affiliation. Use only the configured association level.',
   'language',request_payload->>'language','audience',request_payload->'audience',
   'franchise',category.name,'objective',request_payload->>'objective','tone',tone_label,
   'disclosure',disclosure,'headline',headline,'cta',cta,'cta_type','READ_SOURCE',
   'brand_association_level',0,'max_brand_association_level',0,'min_slides',1,'max_slides',10,
   'creative_allowlist',jsonb_build_array(headline,cta),'community_policy',NULL
 );
 IF request_payload ? 'character_presentation' THEN
 config:=config||jsonb_build_object('character_presentation',request_payload->>'character_presentation');
 END IF;
 IF request_payload ? 'character_direction' THEN
 config:=config||jsonb_build_object('character_direction',request_payload->>'character_direction');
 END IF;
 visual:=jsonb_build_object(
   'schema_version',1,'template_version','social-studio-v3','display_name',request_payload->>'name',
   'required_disclosure',disclosure,'regular_font_path','backend/assets/fonts/Inter-Regular.ttf',
   'bold_font_path','backend/assets/fonts/Inter-Bold.ttf',
   'palette',jsonb_build_object('background','#F7F5EF','text','#132A2A','accent',category.accent),
   'width',1080,'height',1350,'margin',72,'headline_font_size',72,'body_font_size',48,
   'cta_font_size',32,'disclosure_font_size',26,'identity_font_size',32,'minimum_contrast_ratio',4.5
 );
 INSERT INTO public.influencers(id,tenant_id,slug,name)
 VALUES(iid,tenant,'creator-'||replace(iid::text,'-',''),request_payload->>'name');
 INSERT INTO public.missions(id,tenant_id,influencer_id,name,objective)
 VALUES(mid,tenant,iid,request_payload->>'name'||' editorial mission',request_payload->>'objective');
 INSERT INTO public.character_config_versions(id,tenant_id,influencer_id,version,schema_version,payload,content_hash)
 VALUES(cid,tenant,iid,1,1,config,private.visual_hash(config));
 INSERT INTO public.influencer_versions(id,tenant_id,influencer_id,character_config_version_id,version)
 VALUES(vid,tenant,iid,cid,1);
 INSERT INTO public.visual_config_versions(id,tenant_id,influencer_id,version,schema_version,payload,content_hash,font_hashes)
 VALUES(visual_id,tenant,iid,1,1,visual,private.visual_hash(visual),jsonb_build_object(
   'regular','40d692fce188e4471e2b3cba937be967878f631ad3ebbbdcd587687c7ebe0c82',
   'bold','288316099b1e0a47a4716d159098005eef7c0066921f34e3200393dbdb01947f'));
 INSERT INTO public.studio_creations(tenant_id,influencer_id,mission_id,influencer_version_id,
 character_config_version_id,visual_config_version_id,category_id,idempotency_key,schema_version,
 payload,input_hash,created_by,correlation_id)
 VALUES(tenant,iid,mid,vid,cid,visual_id,category.id,request_key,1,request_payload,
 private.visual_hash(request_payload),actor,correlation);
 RETURN iid;
 END $$;
REVOKE ALL ON FUNCTION public.studio_create_influencer(text,jsonb,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.studio_create_influencer(text,jsonb,uuid) TO mediaos_runtime;

CREATE OR REPLACE FUNCTION private.curated_voice_valid(p public.media_profiles) RETURNS boolean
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
 AND (cfg.payload->>'character_presentation' IS NULL OR
 e.metadata->>'gender'=CASE cfg.payload->>'character_presentation'
 WHEN 'MASCULINE' THEN 'male' WHEN 'FEMININE' THEN 'female' WHEN 'NEUTRAL' THEN 'neutral' ELSE '__invalid__' END)
 AND (e.metadata->>'disable_at_unix' IS NULL OR (e.metadata->>'disable_at_unix')::bigint>extract(epoch FROM clock_timestamp()))
 AND c.observed_at<=clock_timestamp() AND c.expires_at>clock_timestamp()
 AND NOT EXISTS(SELECT 1 FROM public.voice_catalog_versions newer WHERE newer.tenant_id=c.tenant_id AND newer.version>c.version)
 AND (e.profile->>'price_checked_at')::timestamptz BETWEEN clock_timestamp()-interval '30 days' AND clock_timestamp()) $$;


ALTER TABLE character_config_versions ADD CONSTRAINT character_direction_bounded CHECK(
 NOT(payload ? 'character_direction') OR payload->'character_direction'='null'::jsonb
 OR (jsonb_typeof(payload->'character_direction')='string'
 AND length(payload->>'character_direction') BETWEEN 1 AND 500
 AND payload->>'character_direction'=btrim(payload->>'character_direction')
 AND payload->>'character_direction' !~ '[[:cntrl:]]'));

-- Identity corrections append exact configuration revisions and an immutable
-- operator receipt. Existing stories/approvals keep their original pins.
CREATE TABLE studio_identity_revisions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 influencer_id uuid NOT NULL, previous_character_config_version_id uuid NOT NULL,
 previous_visual_config_version_id uuid NOT NULL, character_config_version_id uuid NOT NULL,
 influencer_version_id uuid NOT NULL, visual_config_version_id uuid NOT NULL,
 schema_version integer NOT NULL DEFAULT 1 CHECK(schema_version=1),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 input_hash text NOT NULL CHECK(input_hash=private.visual_hash(payload)),
 created_by uuid NOT NULL, correlation_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,influencer_id,previous_character_config_version_id,previous_visual_config_version_id),
 FOREIGN KEY(tenant_id,influencer_id) REFERENCES influencers(tenant_id,id),
 FOREIGN KEY(tenant_id,previous_character_config_version_id,influencer_id) REFERENCES character_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,character_config_version_id,influencer_id) REFERENCES character_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,previous_visual_config_version_id,influencer_id) REFERENCES visual_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,visual_config_version_id,influencer_id) REFERENCES visual_config_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,influencer_version_id,influencer_id) REFERENCES influencer_versions(tenant_id,id,influencer_id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id)
);
ALTER TABLE studio_identity_revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE studio_identity_revisions FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_boundary ON studio_identity_revisions
 USING(tenant_id=context_tenant()) WITH CHECK(tenant_id=context_tenant());
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON studio_identity_revisions
 FOR EACH ROW EXECUTE FUNCTION immutable_record();
REVOKE ALL ON studio_identity_revisions FROM PUBLIC,mediaos_runtime;
GRANT SELECT ON studio_identity_revisions TO mediaos_runtime;

CREATE FUNCTION public.studio_update_identity(iid uuid,expected_character uuid,expected_visual uuid,request_payload jsonb,correlation uuid)
 RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); actor uuid:=public.context_principal();
 current_creator public.influencers; current_version public.influencer_versions;
 current_character public.character_config_versions; current_visual public.visual_config_versions;
 replay public.studio_identity_revisions; config jsonb; visual jsonb; direction text; old_direction text;
 changed_presentation boolean; changed_appearance boolean; config_id uuid:=gen_random_uuid(); version_id uuid:=gen_random_uuid(); visual_id uuid:=gen_random_uuid();
 config_version integer; input_hash text;
 BEGIN
 IF NOT public.has_role('OPERATOR') OR tenant IS NULL OR actor IS NULL THEN
 RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 IF iid IS NULL OR expected_character IS NULL OR expected_visual IS NULL OR correlation IS NULL
 OR request_payload IS NULL OR jsonb_typeof(request_payload)<>'object'
 OR NOT(request_payload ?& ARRAY['name','character_presentation'])
 OR request_payload-ARRAY['name','character_presentation','character_direction']<>'{}'::jsonb
 OR jsonb_typeof(request_payload->'name')<>'string' OR length(request_payload->>'name') NOT BETWEEN 1 AND 100
 OR request_payload->>'name'<>btrim(request_payload->>'name') OR request_payload->>'name' ~ '[[:cntrl:]]'
 OR jsonb_typeof(request_payload->'character_presentation')<>'string'
 OR request_payload->>'character_presentation' NOT IN ('MASCULINE','FEMININE','NEUTRAL') THEN
 RAISE EXCEPTION 'Invalid identity revision' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'character_direction' AND (jsonb_typeof(request_payload->'character_direction')<>'string'
 OR length(request_payload->>'character_direction') NOT BETWEEN 1 AND 500
 OR request_payload->>'character_direction'<>btrim(request_payload->>'character_direction')
 OR request_payload->>'character_direction' ~ '[[:cntrl:]]') THEN
 RAISE EXCEPTION 'Invalid character direction' USING ERRCODE='23514'; END IF;
 SELECT * INTO current_creator FROM public.influencers WHERE tenant_id=tenant AND id=iid FOR UPDATE;
 IF current_creator.id IS NULL THEN RAISE EXCEPTION 'Creator not found' USING ERRCODE='P0002'; END IF;
 SELECT * INTO current_version FROM public.influencer_versions WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 SELECT * INTO current_character FROM public.character_config_versions WHERE tenant_id=tenant AND id=current_version.character_config_version_id;
 SELECT * INTO current_visual FROM public.visual_config_versions WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 IF current_character.id IS NULL OR current_visual.id IS NULL THEN
 RAISE EXCEPTION 'Current identity required' USING ERRCODE='23514'; END IF;
 input_hash:=private.visual_hash(request_payload);
 SELECT * INTO replay FROM public.studio_identity_revisions WHERE tenant_id=tenant AND influencer_id=iid
 AND previous_character_config_version_id=expected_character AND previous_visual_config_version_id=expected_visual;
 IF replay.id IS NOT NULL THEN
 IF replay.input_hash=input_hash AND replay.character_config_version_id=current_character.id AND replay.visual_config_version_id=current_visual.id THEN RETURN iid; END IF;
 RAISE EXCEPTION 'Identity revision conflict; refresh current identity' USING ERRCODE='23505'; END IF;
 IF expected_character<>current_character.id OR expected_visual<>current_visual.id THEN
 RAISE EXCEPTION 'Identity changed; refresh current identity' USING ERRCODE='23514'; END IF;
 old_direction:=coalesce(current_character.payload->>'character_direction',
 (SELECT payload->>'character_direction' FROM public.studio_creations WHERE tenant_id=tenant AND influencer_id=iid));
 direction:=coalesce(request_payload->>'character_direction',old_direction);
 changed_presentation:=(current_character.payload->>'character_presentation') IS DISTINCT FROM (request_payload->>'character_presentation');
 changed_appearance:=changed_presentation OR direction IS DISTINCT FROM old_direction;
 IF NOT changed_presentation AND current_creator.name=request_payload->>'name' AND direction IS NOT DISTINCT FROM old_direction THEN RETURN iid; END IF;
 config:=current_character.payload||jsonb_build_object('character_presentation',request_payload->>'character_presentation',
 'visual_policy','Use only the current human-reviewed, tenant-owned character reference when available. Preserve that approved identity across content and angles. Never impersonate a real person; no configured reference means appearance is pending.'||
 CASE WHEN direction IS NOT NULL THEN ' Character direction for future generation: '||direction ELSE '' END);
 IF direction IS NOT NULL THEN config:=config||jsonb_build_object('character_direction',direction); END IF;
 visual:=current_visual.payload||jsonb_build_object('display_name',request_payload->>'name');
 SELECT coalesce(max(version),0)+1 INTO config_version FROM public.character_config_versions WHERE tenant_id=tenant AND influencer_id=iid;
 INSERT INTO public.character_config_versions(id,tenant_id,influencer_id,version,schema_version,payload,content_hash)
 VALUES(config_id,tenant,iid,config_version,1,config,private.visual_hash(config));
 INSERT INTO public.influencer_versions(id,tenant_id,influencer_id,character_config_version_id,version)
 VALUES(version_id,tenant,iid,config_id,current_version.version+1);
 INSERT INTO public.visual_config_versions(id,tenant_id,influencer_id,version,schema_version,payload,content_hash,font_hashes,reference_path,reference_sha256,reference_metadata)
 VALUES(visual_id,tenant,iid,current_visual.version+1,1,visual,private.visual_hash(visual),current_visual.font_hashes,
 CASE WHEN changed_appearance THEN NULL ELSE current_visual.reference_path END,
 CASE WHEN changed_appearance THEN NULL ELSE current_visual.reference_sha256 END,
 CASE WHEN changed_appearance THEN '{}'::jsonb ELSE current_visual.reference_metadata END);
 UPDATE public.influencers SET name=request_payload->>'name' WHERE tenant_id=tenant AND id=iid;
 INSERT INTO public.studio_identity_revisions(tenant_id,influencer_id,previous_character_config_version_id,previous_visual_config_version_id,
 character_config_version_id,influencer_version_id,visual_config_version_id,payload,input_hash,created_by,correlation_id)
 VALUES(tenant,iid,expected_character,expected_visual,config_id,version_id,visual_id,request_payload,input_hash,actor,correlation);
 RETURN iid;
 END $$;
REVOKE ALL ON FUNCTION public.studio_update_identity(uuid,uuid,uuid,jsonb,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.studio_update_identity(uuid,uuid,uuid,jsonb,uuid) TO mediaos_runtime;
