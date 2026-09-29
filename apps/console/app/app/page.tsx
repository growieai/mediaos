import { headers } from "next/headers";
import { redirect } from "next/navigation";
import CreatorStudio from "../studio/CreatorStudio";
import { verifyServerSession } from "../auth/session";
import styles from "../login/login.module.css";

export const dynamic = "force-dynamic";
export const revalidate = 0;
export const metadata = { title: "Your workspace · Media OS", robots: { index: false, follow: false } };

export default async function Workspace() {
  const check = await verifyServerSession((await headers()).get("cookie") || "");
  if (check.status === "anonymous") redirect("/login");
  if (check.status === "unavailable") return <main className={styles.shell}><section className={styles.card}><a className={styles.brand} href="/">media<span>os</span></a><h1>Workspace temporarily unavailable.</h1><p>We could not verify your session. Your workspace will open once the connection is restored.</p><a className={styles.submit} href="/app">Try again</a><a className={styles.secondary} href="/login">Go to sign in</a></section></main>;
  return <CreatorStudio protectedAccount={check.identity}/>;
}
