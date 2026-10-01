-- Explicit country and appearance directions are immutable creator configuration.
-- Omitted optional fields preserve legacy request hashes and guarded replay semantics.
CREATE FUNCTION private.studio_country_valid(value text) RETURNS boolean
 LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog,public AS $$
 SELECT value=ANY(ARRAY['AD','AE','AF','AG','AI','AL','AM','AO','AQ','AR','AS','AT','AU','AW','AX','AZ','BA','BB','BD','BE','BF','BG','BH','BI','BJ','BL','BM','BN','BO','BQ','BR','BS','BT','BV','BW','BY','BZ','CA','CC','CD','CF','CG','CH','CI','CK','CL','CM','CN','CO','CR','CU','CV','CW','CX','CY','CZ','DE','DJ','DK','DM','DO','DZ','EC','EE','EG','EH','ER','ES','ET','FI','FJ','FK','FM','FO','FR','GA','GB','GD','GE','GF','GG','GH','GI','GL','GM','GN','GP','GQ','GR','GS','GT','GU','GW','GY','HK','HM','HN','HR','HT','HU','ID','IE','IL','IM','IN','IO','IQ','IR','IS','IT','JE','JM','JO','JP','KE','KG','KH','KI','KM','KN','KP','KR','KW','KY','KZ','LA','LB','LC','LI','LK','LR','LS','LT','LU','LV','LY','MA','MC','MD','ME','MF','MG','MH','MK','ML','MM','MN','MO','MP','MQ','MR','MS','MT','MU','MV','MW','MX','MY','MZ','NA','NC','NE','NF','NG','NI','NL','NO','NP','NR','NU','NZ','OM','PA','PE','PF','PG','PH','PK','PL','PM','PN','PR','PS','PT','PW','PY','QA','RE','RO','RS','RU','RW','SA','SB','SC','SD','SE','SG','SH','SI','SJ','SK','SL','SM','SN','SO','SR','SS','ST','SV','SX','SY','SZ','TC','TD','TF','TG','TH','TJ','TK','TL','TM','TN','TO','TR','TT','TV','TW','TZ','UA','UG','UM','US','UY','UZ','VA','VC','VE','VG','VI','VN','VU','WF','WS','YE','YT','ZA','ZM','ZW' ]::text[]) $$;
REVOKE ALL ON FUNCTION private.studio_country_valid(text) FROM PUBLIC;
ALTER TABLE studio_creations ADD CONSTRAINT studio_country_known
 CHECK(NOT(payload ? 'target_country') OR (jsonb_typeof(payload->'target_country')='string'
 AND private.studio_country_valid(payload->>'target_country')));
ALTER TABLE studio_creations ADD CONSTRAINT studio_character_direction_bounded
 CHECK(NOT(payload ? 'character_direction') OR (jsonb_typeof(payload->'character_direction')='string'
 AND length(payload->>'character_direction') BETWEEN 1 AND 500
 AND payload->>'character_direction'=btrim(payload->>'character_direction')
 AND payload->>'character_direction' !~ '[[:cntrl:]]'));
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
 OR request_payload-ARRAY['name','category_id','language','tone','audience','objective','target_country','character_direction']<>'{}'::jsonb THEN
   RAISE EXCEPTION 'Invalid studio input' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'target_country' AND (jsonb_typeof(request_payload->'target_country')<>'string'
 OR NOT private.studio_country_valid(request_payload->>'target_country')) THEN
 RAISE EXCEPTION 'Invalid target country' USING ERRCODE='23514'; END IF;
 IF request_payload ? 'character_direction' AND (jsonb_typeof(request_payload->'character_direction')<>'string'
 OR length(request_payload->>'character_direction') NOT BETWEEN 1 AND 500
 OR request_payload->>'character_direction'<>btrim(request_payload->>'character_direction')
 OR request_payload->>'character_direction' ~ '[[:cntrl:]]') THEN
 RAISE EXCEPTION 'Invalid character direction' USING ERRCODE='23514'; END IF;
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
   'voice',tone_label,'visual_policy','Social editorial design with an abstract identity; no human likeness is configured.' ||
     CASE WHEN request_payload ? 'character_direction' THEN ' Character direction for future generation: ' || (request_payload->>'character_direction') ELSE '' END,
   'brand_policy','No implied brand affiliation. Use only the configured association level.',
   'language',request_payload->>'language','audience',request_payload->'audience',
   'franchise',category.name,'objective',request_payload->>'objective','tone',tone_label,
   'disclosure',disclosure,'headline',headline,'cta',cta,'cta_type','READ_SOURCE',
   'brand_association_level',0,'max_brand_association_level',0,'min_slides',1,'max_slides',10,
   'creative_allowlist',jsonb_build_array(headline,cta),'community_policy',NULL
 );
 visual:=jsonb_build_object(
   'schema_version',1,'template_version','social-editorial-v2','display_name',request_payload->>'name',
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

CREATE OR REPLACE FUNCTION public.organization_research_default(iid uuid) RETURNS uuid
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; cat text; mid uuid; candidates uuid[]; target_country text;
 BEGIN
 IF NOT EXISTS(SELECT 1 FROM public.influencers WHERE tenant_id=tenant AND id=iid) THEN RAISE EXCEPTION 'Creator not found' USING ERRCODE='P0002'; END IF;
 SELECT payload->>'target_country' INTO target_country FROM public.studio_creations WHERE tenant_id=tenant AND influencer_id=iid;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 IF p.id IS NOT NULL THEN
 IF jsonb_array_length(p.payload->'category_ids')<>1 OR jsonb_array_length(p.payload->'geography')>1 THEN RETURN NULL; END IF;
 cat:=p.payload->'category_ids'->>0; mid:=p.mission_id;
 ELSE
 SELECT category_id,mission_id INTO cat,mid FROM public.studio_creations WHERE tenant_id=tenant AND influencer_id=iid;
 END IF;
 IF cat IS NULL OR mid IS NULL OR EXISTS(SELECT 1 FROM public.mission_editorial_policies WHERE tenant_id=tenant AND mission_id=mid) THEN RETURN NULL; END IF;
 SELECT array_agg(d.id ORDER BY d.id) INTO candidates FROM public.organization_research_defaults d
 JOIN public.mission_editorial_policies source ON source.tenant_id=d.tenant_id AND source.id=d.template_policy_id AND source.mission_id=d.template_mission_id
 WHERE d.tenant_id=tenant AND d.category_id=cat AND d.enabled AND (target_country IS NULL OR d.country=target_country) AND d.template_mission_id<>mid
 AND NOT EXISTS(SELECT 1 FROM public.organization_research_defaults newer WHERE newer.tenant_id=d.tenant_id AND newer.category_id=d.category_id AND newer.country=d.country AND newer.version>d.version)
 AND NOT EXISTS(SELECT 1 FROM public.mission_editorial_policies newer WHERE newer.tenant_id=source.tenant_id AND newer.mission_id=source.mission_id AND newer.version>source.version)
 AND (p.id IS NULL OR jsonb_array_length(p.payload->'geography')=0 OR p.payload->'geography'=jsonb_build_array(d.country))
 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements_text(coalesce(p.payload->'audience_segment_ids','[]'::jsonb)) aid WHERE NOT(d.audience_segment_ids ? aid))
 AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements_text(d.audience_segment_ids) aid LEFT JOIN public.audience_segments a ON a.tenant_id=tenant AND a.id::text=aid
 WHERE a.id IS NULL OR a.payload->>'country' IS DISTINCT FROM d.country)
 AND EXISTS(SELECT 1 FROM public.source_definitions s JOIN public.organization_source_coverage c ON c.connector=s.connector AND c.country=s.country
 WHERE s.tenant_id=tenant AND s.enabled AND s.access_policy='PUBLIC_API' AND c.category_id=d.category_id AND c.country=d.country);
 IF cardinality(candidates)=1 THEN RETURN candidates[1]; END IF;
 RETURN NULL; END $$;
