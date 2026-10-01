-- Versioned social layouts preserve all existing manifest and approval checks.
CREATE OR REPLACE FUNCTION private.validate_render_manifest(r public.render_runs, m jsonb, supplied_hash text)
 RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE a public.content_asset_versions; cfg public.visual_config_versions; w public.workflow_runs;
 outcome text; slide jsonb; original jsonb; coverage jsonb; finding jsonb; i int:=0; margin int; right_edge int;
 visual_payload jsonb; template text; regions jsonb; expected_keys text[]:=ARRAY['schema_version','renderer_version','pillow_version','status',
 'draft_sha256','visual_config_sha256','font_sha256','reference_sha256','influencer_version_id','language',
 'caption','caption_coverage','slides','findings'];
 BEGIN
 SELECT * INTO a FROM public.content_asset_versions WHERE tenant_id=r.tenant_id AND id=r.asset_version_id;
 SELECT * INTO cfg FROM public.visual_config_versions WHERE tenant_id=r.tenant_id AND id=r.visual_config_version_id;
 SELECT * INTO w FROM public.workflow_runs WHERE tenant_id=r.tenant_id AND id=r.workflow_run_id;
 IF m IS NULL OR jsonb_typeof(m) IS DISTINCT FROM 'object' OR octet_length(m::text)>2000000
 OR NOT(m ?& expected_keys) OR m-expected_keys<>'{}'::jsonb
 OR supplied_hash IS NULL OR supplied_hash IS DISTINCT FROM private.visual_hash(m)
 OR m->>'schema_version' IS DISTINCT FROM '1' OR m->>'renderer_version' IS DISTINCT FROM 'pillow-editorial-v1'
 OR coalesce(length(m->>'pillow_version'),0) NOT BETWEEN 1 AND 40
 OR m->>'draft_sha256' IS DISTINCT FROM private.visual_hash(a.payload)
 OR m->>'influencer_version_id' IS DISTINCT FROM w.influencer_version_id::text
 OR m->>'language' IS DISTINCT FROM a.payload->>'language'
 OR m->'caption' IS DISTINCT FROM a.payload->'caption'
 OR m->'font_sha256' IS DISTINCT FROM cfg.font_hashes
 OR m->'reference_sha256' IS DISTINCT FROM coalesce(to_jsonb(cfg.reference_sha256),'null'::jsonb)
 OR jsonb_typeof(m->'slides') IS DISTINCT FROM 'array'
 OR jsonb_typeof(m->'findings') IS DISTINCT FROM 'array' THEN
 RAISE EXCEPTION 'Invalid render manifest or pinned input hashes' USING ERRCODE='23514'; END IF;
 visual_payload:=jsonb_set(jsonb_set(cfg.payload,'{regular_font_path}',cfg.font_hashes->'regular'),'{bold_font_path}',cfg.font_hashes->'bold');
 IF m->>'visual_config_sha256' IS DISTINCT FROM private.visual_hash(visual_payload)
 OR jsonb_array_length(m->'slides')<>jsonb_array_length(a.payload->'slides') THEN
 RAISE EXCEPTION 'Render configuration or slide count mismatch' USING ERRCODE='23514'; END IF;
 outcome:='PASS';
 FOR finding IN SELECT value FROM jsonb_array_elements(m->'findings') LOOP
 IF jsonb_typeof(finding) IS DISTINCT FROM 'object'
 OR jsonb_typeof(finding->'severity') IS DISTINCT FROM 'string'
 OR finding->>'severity' NOT IN ('BLOCKED','REVISION_REQUIRED')
 OR NOT(finding ?& ARRAY['code','severity','field_path','message','slide_index'])
 OR finding-ARRAY['code','severity','field_path','message','slide_index']<>'{}'::jsonb
 OR coalesce(length(finding->>'code'),0)=0 OR coalesce(length(finding->>'message'),0)=0 THEN
 RAISE EXCEPTION 'Invalid visual QA finding' USING ERRCODE='23514'; END IF;
 IF finding->>'severity'='BLOCKED' THEN outcome:='BLOCKED';
 ELSIF outcome='PASS' THEN outcome:='REVISION_REQUIRED'; END IF;
 END LOOP;
 IF m->>'status' IS DISTINCT FROM outcome THEN
 RAISE EXCEPTION 'Visual QA result must match findings' USING ERRCODE='23514'; END IF;
 -- Preserve deterministic rejection diagnostics instead of turning an expected
 -- disclosure-policy BLOCK into an execution failure. Coverage below still has
 -- to retain the exact draft disclosure, and only PASS can be approved/exported.
 IF cfg.payload->>'required_disclosure' IS DISTINCT FROM a.payload->>'disclosure'
 AND (outcome<>'BLOCKED' OR NOT EXISTS(
   SELECT 1 FROM jsonb_array_elements(m->'findings') AS f
   WHERE f->>'code'='DISCLOSURE_MISMATCH' AND f->>'severity'='BLOCKED'
     AND f->>'field_path'='disclosure')) THEN
 RAISE EXCEPTION 'Disclosure mismatch must produce an explicit visual QA block' USING ERRCODE='23514'; END IF;
 PERFORM private.check_text_coverage(m->'caption_coverage','caption',a.payload->'caption'->>'text',
 a.payload->'caption'->'fact_ids','CAPTION',NULL,NULL,true);
 margin:=(cfg.payload->>'margin')::int; right_edge:=1080-margin;
 template:=cfg.payload->>'template_version';
 IF template IS NULL OR template NOT IN ('editorial-v1','social-editorial-v2','social-studio-v3') THEN
 RAISE EXCEPTION 'Unknown visual template version' USING ERRCODE='23514'; END IF;
 FOR slide IN SELECT value FROM jsonb_array_elements(m->'slides') LOOP
 i:=i+1; original:=a.payload->'slides'->(i-1);
 IF jsonb_typeof(slide) IS DISTINCT FROM 'object'
 OR NOT(slide ?& ARRAY['index','filename','sha256','width','height','text_coverage','overflow'])
 OR slide-ARRAY['index','filename','sha256','width','height','text_coverage','overflow']<>'{}'::jsonb
 OR slide->'index' IS DISTINCT FROM to_jsonb(i) OR slide->'width' IS DISTINCT FROM '1080'::jsonb
 OR slide->'height' IS DISTINCT FROM '1350'::jsonb
 OR jsonb_typeof(slide->'text_coverage') IS DISTINCT FROM 'array'
 OR jsonb_array_length(slide->'text_coverage')<>5
 OR jsonb_typeof(slide->'overflow') IS DISTINCT FROM 'boolean' THEN
 RAISE EXCEPTION 'Invalid rendered slide structure' USING ERRCODE='23514'; END IF;
 IF outcome='PASS' THEN
 IF slide->'overflow'<>'false'::jsonb OR slide->>'filename' IS DISTINCT FROM ('slide-'||lpad(i::text,2,'0')||'.png')
 OR coalesce(slide->>'sha256','') !~ '^[0-9a-f]{64}$' THEN
 RAISE EXCEPTION 'Passing slide must have an immutable numbered PNG without overflow' USING ERRCODE='23514'; END IF;
 ELSE
 IF slide->'filename'<>'null'::jsonb OR slide->'sha256'<>'null'::jsonb THEN
 RAISE EXCEPTION 'Failed visual QA cannot carry publishable PNGs' USING ERRCODE='23514'; END IF;
 END IF;
 coverage:=slide->'text_coverage';
 IF template='editorial-v1' THEN
 regions:=jsonb_build_array(
   jsonb_build_array(margin,72,right_edge-176,168),
   jsonb_build_array(margin,238,right_edge,426),
   jsonb_build_array(margin,458,right_edge,1000),
   jsonb_build_array(margin,1042,right_edge,1142),
   jsonb_build_array(margin,1198,right_edge,1296));
 ELSIF template='social-studio-v3' THEN
 -- Exact v3 geometry mirrors studio_template.studio_regions. Decorations and
 -- portrait areas remain outside all five immutable text fields.
 regions:=jsonb_build_array(
   jsonb_build_array(margin+80,76,right_edge-96,156),
   CASE WHEN i=1 THEN jsonb_build_array(margin,216,580,576)
     ELSE jsonb_build_array(margin,218,right_edge-136,434) END,
   CASE WHEN i=1 THEN jsonb_build_array(margin+32,632,right_edge-32,1044)
     WHEN i=jsonb_array_length(m->'slides') THEN jsonb_build_array(margin+40,514,right_edge-40,1004)
     ELSE jsonb_build_array(margin+40,518,right_edge-40,1036) END,
   CASE WHEN i>1 AND i=jsonb_array_length(m->'slides')
     THEN jsonb_build_array(margin+32,1072,right_edge-104,1180)
     ELSE jsonb_build_array(margin,1092,right_edge-88,1182) END,
   jsonb_build_array(margin,1222,right_edge,1304));
 ELSE
 -- These exact regions mirror social_template.social_regions. No caller can
 -- move verified text outside the visible canvas or beneath another field.
 regions:=jsonb_build_array(
   jsonb_build_array(margin,76,right_edge-176,152),
   CASE WHEN i=1 THEN jsonb_build_array(margin,208,688,524)
     ELSE jsonb_build_array(margin,228,right_edge,432) END,
   CASE WHEN i=1 THEN jsonb_build_array(margin,584,right_edge,1008)
     WHEN i=jsonb_array_length(m->'slides') THEN jsonb_build_array(margin+32,494,right_edge-32,982)
     ELSE jsonb_build_array(margin+32,494,right_edge-32,1016) END,
   jsonb_build_array(margin+CASE WHEN i>1 AND i=jsonb_array_length(m->'slides') THEN 32 ELSE 0 END,
     1070,right_edge-88,1174),
   jsonb_build_array(margin,1222,right_edge,1304));
 END IF;
 PERFORM private.check_text_coverage(coverage->0,'display_name',cfg.payload->>'display_name','[]'::jsonb,
 'IMAGE',(cfg.payload->>'identity_font_size')::int,regions->0,outcome='PASS');
 PERFORM private.check_text_coverage(coverage->1,'slides['||(i-1)::text||'].headline',original->'headline'->>'text',original->'headline'->'fact_ids',
 'IMAGE',(cfg.payload->>'headline_font_size')::int,regions->1,outcome='PASS');
 PERFORM private.check_text_coverage(coverage->2,'slides['||(i-1)::text||'].body',original->'body'->>'text',original->'body'->'fact_ids',
 'IMAGE',(cfg.payload->>'body_font_size')::int,regions->2,outcome='PASS');
 PERFORM private.check_text_coverage(coverage->3,'cta',a.payload->'cta'->>'text',a.payload->'cta'->'fact_ids',
 'IMAGE',(cfg.payload->>'cta_font_size')::int,regions->3,outcome='PASS');
 PERFORM private.check_text_coverage(coverage->4,'disclosure',a.payload->>'disclosure','[]'::jsonb,
 'IMAGE',(cfg.payload->>'disclosure_font_size')::int,regions->4,outcome='PASS');
 END LOOP;
 RETURN outcome;
 END $$;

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



-- Append, never replace, a visual revision for every configured influencer.
-- The version guard serializes on the owner; prior renders and approvals retain
-- their historical identities and require a fresh visual decision for v3.
DO $$
DECLARE owner_row record; current_row public.visual_config_versions; next_payload jsonb;
BEGIN
 FOR owner_row IN SELECT id,tenant_id FROM public.influencers ORDER BY tenant_id,id LOOP
  PERFORM 1 FROM public.influencers WHERE id=owner_row.id AND tenant_id=owner_row.tenant_id FOR UPDATE;
  SELECT * INTO current_row FROM public.visual_config_versions
   WHERE tenant_id=owner_row.tenant_id AND influencer_id=owner_row.id ORDER BY version DESC LIMIT 1;
  IF current_row.id IS NOT NULL AND current_row.payload->>'template_version' IN ('editorial-v1','social-editorial-v2') THEN
   next_payload:=jsonb_set(current_row.payload,'{template_version}','"social-studio-v3"'::jsonb);
   INSERT INTO public.visual_config_versions(tenant_id,influencer_id,version,schema_version,
    payload,content_hash,font_hashes,reference_path,reference_sha256,reference_metadata)
   VALUES(current_row.tenant_id,current_row.influencer_id,current_row.version+1,current_row.schema_version,
    next_payload,private.visual_hash(next_payload),current_row.font_hashes,current_row.reference_path,
    current_row.reference_sha256,current_row.reference_metadata);
  END IF;
 END LOOP;
END $$;
