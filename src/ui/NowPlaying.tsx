import { ConfirmModal, Field, PanelSectionRow, showModal, SliderField, ToggleField } from "@decky/ui";
import { ReactNode } from "react";
import { HaqEngineOption, ScopeResult, Settings } from "../api";
import { HaqEngineControl } from "./useHaqEngine";
import {
  FPS_CAPS,
  capWarning,
  engineCapRule,
  frameLimitTip,
  lowLatencyRule,
  scopeSummary,
  showAutoMultiplier,
  supportsLowLatency,
  haqengineAction,
  LOAD_CAPS,
  loadCapLabel,
  multiplierToPosition,
  MULTIPLIERS,
  engineMultiplier,
  PRESET_LABELS,
  PRESET_ORDER,
  scopeLine,
  scopeTitle,
  engineRowKind,
  showExtraImage,
  showHaqEngineOptions,
} from "../logic";
import { S } from "../strings";
import { useInfo } from "./info";
import { ActionChoice, Hint, InlineAction, PlainButton, PrimaryButton, SegmentedChoice } from "./theme";

interface Props {
  scope: ScopeResult;
  running: boolean;
  saved: boolean;
  picker: ReactNode;
  create: ReactNode;
  onMultiplier: (position: number) => void;
  onChange: (s: Settings) => void;
  onFpsCap: (cap: number) => void;
  onEngine: (engine: "lsfg" | "haqengine") => void;
  onHaqEngineOption: (name: HaqEngineOption, value: boolean | number) => void;
  haqengine: HaqEngineControl;
  onSaveForGame: () => void;
  onUseDefault: () => void;
}

export function NowPlaying(props: Props) {
  const { scope, running, saved, picker, create, onMultiplier, onChange, onFpsCap, onEngine, onHaqEngineOption, haqengine, onSaveForGame, onUseDefault } =
    props;
  const p = scope.profile;
  const info = {
    frameGen: useInfo(showHaqEngineOptions(scope) ? S.frameGenHaqInfo : S.frameGenInfo),
    toggle: useInfo(S.frameGenToggleInfo),
    preset: useInfo(S.presetInfo),
    fpsCap: useInfo(S.fpsCapInfo),
    engine: useInfo(S.engineInfo),
    save: useInfo(S.saveForGameInfo),
    del: useInfo(S.useDefaultInfo),
    tip: useInfo(frameLimitTip(p.multiplier)),
    overlay: useInfo(S.overlayNote),
  };
  const summary = `${scopeSummary(scope)}${saved ? `  ${S.saved}` : ""}`;
  const haqActive = showHaqEngineOptions(scope);
  const warning = scope.enabled ? capWarning(scope.fps_cap ?? 0, engineMultiplier(p.multiplier)) : null;
  return (
    <>
      {running ? (
        <>
          <PanelSectionRow>
            <Field label={scopeTitle({ ...scope, running })} description={`${scopeLine({ ...scope, running })} · ${summary}`} bottomSeparator="none" />
          </PanelSectionRow>
          {scope.game && scope.scope === "default" && (
            <>
              <PrimaryButton onClick={onSaveForGame}>{S.saveForGame(scope.game)}</PrimaryButton>
              {info.save && <Hint>{info.save}</Hint>}
            </>
          )}
        </>
      ) : (
        <>
          {picker}
          <Hint>{summary}</Hint>
          {create}
        </>
      )}
      <PanelSectionRow>
        <ToggleField
          label={S.frameGenToggle}
          description={info.toggle}
          checked={scope.enabled}
          onChange={(on) => onMultiplier(on ? multiplierToPosition(true, p.multiplier) : 0)}
        />
      </PanelSectionRow>
      {scope.enabled && (
        <PanelSectionRow>
          <SliderField
            label={S.multiplier}
            description={info.frameGen}
            value={engineMultiplier(p.multiplier)}
            min={MULTIPLIERS[0]}
            max={MULTIPLIERS[MULTIPLIERS.length - 1]}
            step={1}
            notchCount={MULTIPLIERS.length}
            notchTicksVisible
            notchLabels={MULTIPLIERS.map((m, i) => ({ notchIndex: i, label: `${m}x` }))}
            onChange={(m) => onMultiplier(multiplierToPosition(true, m))}
          />
        </PanelSectionRow>
      )}
      {scope.enabled && !haqActive && (
        <SegmentedChoice
          label={S.preset}
          description={p.preset ? info.preset : S.presetCustom}
          options={PRESET_ORDER.map((key) => ({ value: key, label: PRESET_LABELS[key] }))}
          value={(p.preset as (typeof PRESET_ORDER)[number] | null) ?? null}
          onChange={(key) => onChange({ preset: key })}
        />
      )}
      {haqengine.status && engineRowKind(scope, haqengine.status) && (
        <EngineRow scope={scope} haqengine={haqengine} description={info.engine} onEngine={onEngine} />
      )}
      {showHaqEngineOptions(scope) && <HaqEngineFeatureRows scope={scope} onOption={onHaqEngineOption} />}
      <SegmentedChoice
        label={S.fpsCap}
        description={info.fpsCap}
        options={FPS_CAPS.map((cap) => ({ value: String(cap), label: cap === 0 ? "Off" : String(cap) }))}
        value={String(scope.fps_cap ?? 0)}
        onChange={(v) => onFpsCap(Number(v))}
      />
      {haqActive && (
        <HaqEngineCapRows scope={scope} version={haqengine.status?.version ?? null} onOption={onHaqEngineOption} />
      )}
      {warning ? <Hint>{warning}</Hint> : scope.enabled && info.tip && <Hint>{info.tip}</Hint>}
      {scope.enabled && info.overlay && <Hint>{info.overlay}</Hint>}
      {scope.game && scope.scope === "game" && (
        <>
          <PlainButton
            onClick={() =>
              showModal(
                <ConfirmModal
                  strTitle={S.deleteConfirmTitle}
                  strOKButtonText={S.deleteConfirmOk}
                  strCancelButtonText={S.cancel}
                  onOK={onUseDefault}
                >
                  {S.deleteConfirmBody(scope.game ?? "")}
                </ConfirmModal>
              )
            }
          >
            {S.useDefault}
          </PlainButton>
          {info.del && <Hint>{info.del}</Hint>}
        </>
      )}
    </>
  );
}

type OptionRowsProps = { scope: ScopeResult; onOption: (name: HaqEngineOption, value: boolean | number) => void };

function HaqEngineFeatureRows({ scope, onOption }: OptionRowsProps) {
  const o = scope.haqengine_options;
  const info = { auto: useInfo(S.hqAutoInfo), overlay: useInfo(S.hqOverlayInfo), extraImage: useInfo(S.hqExtraImageInfo) };
  return (
    <>
      {showAutoMultiplier(scope) && (
        <PanelSectionRow>
          <ToggleField label={S.hqAuto} description={info.auto} checked={o.auto} onChange={(v) => onOption("auto", v)} />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ToggleField label={S.hqOverlay} description={info.overlay} checked={o.overlay} onChange={(v) => onOption("overlay", v)} />
      </PanelSectionRow>
      {showExtraImage(scope) && (
        <PanelSectionRow>
          <ToggleField label={S.hqExtraImage} description={info.extraImage} checked={o.extra_image} onChange={(v) => onOption("extra_image", v)} />
        </PanelSectionRow>
      )}
    </>
  );
}

function HaqEngineCapRows({ scope, version, onOption }: OptionRowsProps & { version: string | null }) {
  const o = scope.haqengine_options;
  const info = { engineCap: useInfo(S.hqEngineCapInfo), lowLatency: useInfo(S.hqLowLatencyInfo), loadCap: useInfo(S.hqLoadCapInfo) };
  const engineCap = engineCapRule(scope);
  const lowLatency = lowLatencyRule(scope);
  return (
    <>
      <PanelSectionRow>
        <ToggleField
          label={S.hqEngineCap}
          description={engineCap.reason ?? info.engineCap}
          disabled={engineCap.disabled}
          checked={engineCap.checked}
          onChange={(v) => onOption("engine_cap", v)}
        />
      </PanelSectionRow>
      {supportsLowLatency(version) && (
        <PanelSectionRow>
          <ToggleField
            label={S.hqLowLatency}
            description={lowLatency.reason ?? info.lowLatency}
            disabled={lowLatency.disabled}
            checked={lowLatency.checked}
            onChange={(v) => onOption("low_latency", v)}
          />
        </PanelSectionRow>
      )}
      <SegmentedChoice
        label={S.hqLoadCap}
        description={info.loadCap}
        options={LOAD_CAPS.map((cap) => ({ value: String(cap), label: loadCapLabel(cap) }))}
        value={String(o.load_cap)}
        onChange={(v) => onOption("load_cap", Number(v))}
      />
    </>
  );
}

function EngineRow({
  scope,
  haqengine,
  description,
  onEngine,
}: {
  scope: ScopeResult;
  haqengine: HaqEngineControl;
  description?: ReactNode;
  onEngine: (engine: "lsfg" | "haqengine") => void;
}) {
  const status = haqengine.status!;
  const action = haqengineAction(status);
  const button = action.label && (
    <InlineAction
      note={action.line}
      action={haqengine.busy ? S.haqengineInstalling : action.label}
      disabled={haqengine.busy}
      onClick={haqengine.install}
    />
  );
  if (engineRowKind(scope, status) !== "choice") {
    return <ActionChoice label={S.engine}>{button}</ActionChoice>;
  }
  return (
    <SegmentedChoice
      label={S.engine}
      description={description}
      options={[
        { value: "lsfg", label: "lsfg-vk" },
        { value: "haqengine", label: "HaqEngine" },
      ]}
      value={scope.engine}
      onChange={(v) => onEngine(v as "lsfg" | "haqengine")}
    >
      {button}
    </SegmentedChoice>
  );
}
