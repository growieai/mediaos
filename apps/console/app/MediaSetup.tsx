"use client";

import VoiceChoices from "./studio/VoiceChoices";

type Props = { tenant: string; token: string; influencerId: string; visualConfigVersionId: string | null; canSave: boolean; onSaved: () => Promise<void> };

export default function MediaSetup({ tenant, token, influencerId, visualConfigVersionId, canSave, onSaved }: Props) {
  return <details aria-label="Speaking voice setup"><summary>Choose or change the speaking voice</summary>
    <VoiceChoices session={{ tenant, token }} influencerId={influencerId} visualConfigVersionId={visualConfigVersionId} canSave={canSave} onSaved={onSaved}/>
  </details>;
}
