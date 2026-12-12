import { ConfirmModal, PanelSectionRow, showModal, ToggleField } from "@decky/ui";
import { toaster } from "@decky/api";
import { useState } from "react";
import { healthCheck, resetLsfgConfig } from "../api";
import { describeError } from "../logic";
import { S } from "../strings";
import { useInfo } from "./info";
import { RemoveData } from "./RemoveData";
import { DangerButton, Hint, PlainButton } from "./theme";
import { HaqEngineControl } from "./useHaqEngine";

function HealthModal({ ok, summary, details, closeModal }: { ok: boolean; summary: string; details: string; closeModal?: () => void }) {
  return (
    <ConfirmModal strTitle={S.healthCheck} strOKButtonText={S.close} bAlertDialog closeModal={closeModal}>
      <p>{ok ? "✓ " : "✗ "}{summary}</p>
      {details && <pre style={{ fontSize: 12, whiteSpace: "pre-wrap", maxHeight: 300, overflow: "auto" }}>{details}</pre>}
    </ConfirmModal>
  );
}

const RESET_COOLDOWN_MS = 2000;

export function ResetConfigButton({ onDone }: { onDone: () => void }) {
  const info = useInfo(S.resetConfigInfo);
  const [resetting, setResetting] = useState(false);
  return (
    <>
      <DangerButton
        disabled={resetting}
        onClick={() =>
          showModal(
            <ConfirmModal
              strTitle={S.resetConfigConfirmTitle}
              strOKButtonText={S.resetConfirmOk}
              strCancelButtonText={S.cancel}
              onOK={async () => {
                setResetting(true);
                try {
                  const r = await resetLsfgConfig();
                  const body = !r.ok ? describeError(r.error) : r.unchanged ? S.resetConfigClean : S.resetConfigDone(r.backup);
                  toaster.toast({ title: S.title, body });
                } finally {
                  setTimeout(() => setResetting(false), RESET_COOLDOWN_MS);
                }
                onDone();
              }}
            >
              {S.resetConfigConfirmBody}
            </ConfirmModal>
          )
        }
      >
        {S.resetConfig}
      </DangerButton>
      {info && <Hint>{info}</Hint>}
    </>
  );
}

export function Troubleshooting({
  debugLog,
  onDebugLog,
  onShowLog,
}: {
  debugLog: boolean;
  onDebugLog: (on: boolean) => void;
  onShowLog: () => void;
}) {
  const [checking, setChecking] = useState(false);
  return (
    <>
      <PlainButton
        disabled={checking}
        onClick={async () => {
          setChecking(true);
          try {
            showModal(<HealthModal {...await healthCheck()} />);
          } finally {
            setChecking(false);
          }
        }}
      >
        {checking ? S.checking : S.healthCheck}
      </PlainButton>
      <PanelSectionRow>
        <ToggleField label={S.debugLog} description={S.debugLogNote} checked={debugLog} onChange={onDebugLog} />
      </PanelSectionRow>
      <PlainButton onClick={onShowLog}>{S.showLog}</PlainButton>
    </>
  );
}

export function DangerZone({
  onReset,
  onRemoved,
  onConfigReset,
  haqengine,
}: {
  onReset: () => void;
  onRemoved: () => void;
  onConfigReset: () => void;
  haqengine: HaqEngineControl;
}) {
  const resetInfo = useInfo(S.resetInfo);
  return (
    <>
      <ResetConfigButton onDone={onConfigReset} />
      <DangerButton
        onClick={() =>
          showModal(
            <ConfirmModal strTitle={S.resetConfirmTitle} strOKButtonText={S.resetConfirmOk} strCancelButtonText={S.cancel} onOK={onReset}>
              {S.resetConfirmBody}
            </ConfirmModal>
          )
        }
      >
        {S.resetProfiles}
      </DangerButton>
      {resetInfo && <Hint>{resetInfo}</Hint>}
      {haqengine.status?.installed && (
        <DangerButton
          disabled={haqengine.busy}
          onClick={() =>
            showModal(
              <ConfirmModal
                strTitle={S.haqengineRemoveTitle}
                strOKButtonText={S.haqengineRemove}
                strCancelButtonText={S.cancel}
                onOK={haqengine.remove}
              >
                {S.haqengineRemoveBody}
              </ConfirmModal>
            )
          }
        >
          {S.haqengineRemove}
        </DangerButton>
      )}
      <RemoveData onDone={onRemoved} />
    </>
  );
}
