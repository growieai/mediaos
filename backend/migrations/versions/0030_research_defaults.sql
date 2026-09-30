CREATE TABLE organization_research_defaults (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), tenant_id uuid NOT NULL REFERENCES tenants,
 category_id text NOT NULL REFERENCES studio_categories(id), country text NOT NULL CHECK(country ~ '^[A-Z]{2}$'),
 version int NOT NULL CHECK(version>0), enabled boolean NOT NULL,
 template_mission_id uuid NOT NULL, template_policy_id uuid NOT NULL, audience_segment_ids jsonb NOT NULL,
 created_by uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,category_id,country,version),
 FOREIGN KEY(tenant_id,template_mission_id) REFERENCES missions(tenant_id,id),
 FOREIGN KEY(tenant_id,template_policy_id) REFERENCES mission_editorial_policies(tenant_id,id),
 FOREIGN KEY(tenant_id,created_by) REFERENCES tenant_memberships(tenant_id,principal_id),
 CHECK(jsonb_typeof(audience_segment_ids)='array' AND jsonb_array_length(audience_segment_ids) BETWEEN 1 AND 20)
);
ALTER TABLE organization_research_defaults ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_research_defaults FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_boundary ON organization_research_defaults USING(tenant_id=context_tenant()) WITH CHECK(tenant_id=context_tenant());
GRANT SELECT ON organization_research_defaults TO mediaos_runtime;
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON organization_research_defaults FOR EACH ROW EXECUTE FUNCTION immutable_record();
ALTER TABLE organization_policy_adoptions ADD COLUMN default_binding_id uuid;
ALTER TABLE organization_policy_adoptions ADD FOREIGN KEY(tenant_id,default_binding_id) REFERENCES organization_research_defaults(tenant_id,id);

CREATE FUNCTION public.organization_configure_default(cat text, nation text, mid uuid, pid uuid, audiences jsonb, expected int, active boolean) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); latest public.organization_research_defaults; source public.mission_editorial_policies; result uuid;
 BEGIN
 IF NOT public.has_role('ADMIN') THEN RAISE EXCEPTION 'Administrator required' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-defaults:'||tenant::text,0));
 SELECT * INTO latest FROM public.organization_research_defaults WHERE tenant_id=tenant AND category_id=cat AND country=nation ORDER BY version DESC LIMIT 1;
 IF expected IS NULL OR coalesce(latest.version,0)<>expected THEN RAISE EXCEPTION 'Research default revision conflict' USING ERRCODE='23505'; END IF;
 SELECT * INTO source FROM public.mission_editorial_policies WHERE tenant_id=tenant AND id=pid AND mission_id=mid;
 IF source.id IS NULL OR active IS NULL OR nation IS NULL OR nation !~ '^[A-Z]{2}$'
 OR NOT EXISTS(SELECT 1 FROM public.studio_categories WHERE id=cat AND enabled)
 OR audiences IS NULL OR jsonb_typeof(audiences)<>'array' OR jsonb_array_length(audiences) NOT BETWEEN 1 AND 20
 OR (SELECT count(DISTINCT value) FROM jsonb_array_elements(audiences))<>jsonb_array_length(audiences)
 OR EXISTS(SELECT 1 FROM jsonb_array_elements(audiences) item LEFT JOIN public.audience_segments a ON a.tenant_id=tenant AND a.id::text=item#>>'{}'
 WHERE jsonb_typeof(item)<>'string' OR a.id IS NULL OR a.payload->>'country' IS DISTINCT FROM nation) THEN
 RAISE EXCEPTION 'Exact owned policy and compatible audience required' USING ERRCODE='23514'; END IF;
 IF active AND (EXISTS(SELECT 1 FROM public.mission_editorial_policies WHERE tenant_id=tenant AND mission_id=mid AND version>source.version)
 OR NOT EXISTS(SELECT 1 FROM public.source_definitions s JOIN public.organization_source_coverage c ON c.connector=s.connector AND c.country=s.country
 WHERE s.tenant_id=tenant AND s.enabled AND s.access_policy='PUBLIC_API' AND c.category_id=cat AND c.country=nation)) THEN
 RAISE EXCEPTION 'Current policy and configured source coverage required' USING ERRCODE='23514'; END IF;
 INSERT INTO public.organization_research_defaults(tenant_id,category_id,country,version,enabled,template_mission_id,template_policy_id,audience_segment_ids,created_by)
 VALUES(tenant,cat,nation,expected+1,active,mid,pid,audiences,public.context_principal()) RETURNING id INTO result;
 RETURN result; END $$;

-- Read-only candidate selection is shared by the profile preview and guarded application.
CREATE FUNCTION public.organization_research_default(iid uuid) RETURNS uuid
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; cat text; mid uuid; candidates uuid[];
 BEGIN
 IF NOT EXISTS(SELECT 1 FROM public.influencers WHERE tenant_id=tenant AND id=iid) THEN RAISE EXCEPTION 'Creator not found' USING ERRCODE='P0002'; END IF;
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
 WHERE d.tenant_id=tenant AND d.category_id=cat AND d.enabled AND d.template_mission_id<>mid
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

CREATE FUNCTION public.organization_apply_default(iid uuid, binding uuid) RETURNS uuid
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 DECLARE tenant uuid:=public.context_tenant(); p public.organization_profiles; d public.organization_research_defaults;
 source public.mission_editorial_policies; mid uuid; data jsonb; profile_id uuid; policy_id uuid;
 BEGIN
 IF NOT public.has_role('OPERATOR') THEN RAISE EXCEPTION 'Operator required' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-profile:'||tenant::text||':'||iid::text,0));
 PERFORM pg_advisory_xact_lock(hashtextextended('organization-defaults:'||tenant::text,0));
 IF binding IS NULL OR public.organization_research_default(iid) IS DISTINCT FROM binding THEN
 RAISE EXCEPTION 'Current compatible approved research default required' USING ERRCODE='23514'; END IF;
 SELECT * INTO d FROM public.organization_research_defaults WHERE tenant_id=tenant AND id=binding;
 SELECT * INTO source FROM public.mission_editorial_policies WHERE tenant_id=tenant AND id=d.template_policy_id;
 SELECT * INTO p FROM public.organization_profiles WHERE tenant_id=tenant AND influencer_id=iid ORDER BY version DESC LIMIT 1;
 IF p.id IS NULL THEN
 SELECT mission_id INTO mid FROM public.studio_creations WHERE tenant_id=tenant AND influencer_id=iid;
 data:=jsonb_build_object('schema_version',1,'category_ids',jsonb_build_array(d.category_id),'audience_segment_ids',d.audience_segment_ids,'geography',jsonb_build_array(d.country),'topics','[]'::jsonb);
 ELSE
 mid:=p.mission_id; data:=p.payload;
 IF jsonb_array_length(data->'geography')=0 THEN data:=jsonb_set(data,'{geography}',jsonb_build_array(d.country)); END IF;
 IF jsonb_array_length(data->'audience_segment_ids')=0 THEN data:=jsonb_set(data,'{audience_segment_ids}',d.audience_segment_ids); END IF;
 END IF;
 profile_id:=public.organization_profile(iid,mid,coalesce(p.version,0),data);
 INSERT INTO public.mission_editorial_policies(tenant_id,mission_id,version,schema_version,payload)
 VALUES(tenant,mid,1,source.schema_version,source.payload) RETURNING id INTO policy_id;
 INSERT INTO public.organization_policy_adoptions(tenant_id,influencer_id,source_policy_id,target_policy_id,profile_id,created_by,default_binding_id)
 VALUES(tenant,iid,source.id,policy_id,profile_id,public.context_principal(),binding);
 RETURN policy_id; END $$;
REVOKE ALL ON FUNCTION public.organization_configure_default(text,text,uuid,uuid,jsonb,int,boolean),public.organization_research_default(uuid),public.organization_apply_default(uuid,uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.organization_configure_default(text,text,uuid,uuid,jsonb,int,boolean),public.organization_research_default(uuid),public.organization_apply_default(uuid,uuid) TO mediaos_runtime;
