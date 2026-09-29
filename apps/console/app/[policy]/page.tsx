import type { Metadata } from "next";
import { notFound } from "next/navigation";
import PolicyPage from "../policies/PolicyPage";
import { policies, policyFor } from "../policies/content";

export const dynamicParams = false;
export function generateStaticParams() { return policies.map(policy => ({ policy: policy.slug })); }
export async function generateMetadata({ params }: { params: Promise<{ policy: string }> }): Promise<Metadata> {
  const policy = policyFor((await params).policy);
  if (!policy) return {};
  return { title: `${policy.title} · Media OS`, description: policy.summary, alternates: { canonical: `/${policy.slug}` } };
}
export default async function PublicPolicy({ params }: { params: Promise<{ policy: string }> }) {
  const policy = policyFor((await params).policy);
  if (!policy) notFound();
  return <PolicyPage policy={policy}/>;
}
