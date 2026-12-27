import { PanelSectionRow, SliderField, ToggleField } from "@decky/ui";
import { ProfileInfo, Settings } from "../api";
import { S } from "../strings";
import { useInfo } from "./info";
import { Hint } from "./theme";

export function Advanced({
  profile,
  onChange,
  gamescope,
  onGamescope,
  haqengine,
}: {
  profile: ProfileInfo;
  onChange: (s: Settings) => void;
  gamescope: boolean;
  onGamescope: (on: boolean) => void;
  haqengine: boolean;
}) {
  const hint = useInfo(S.advancedHint);
  return (
    <>
      {hint && <Hint>{hint}</Hint>}
      {!haqengine && (
        <PanelSectionRow>
          <SliderField
            label={S.flowScale}
            description={S.flowScaleInfo}
            value={profile.flow_scale}
            min={0.25}
            max={1}
            step={0.05}
            showValue
            onChange={(v) => onChange({ flow_scale: Math.round(v * 100) / 100 })}
          />
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ToggleField label={S.gamescope} description={S.gamescopeNote} bottomSeparator={haqengine ? "none" : "standard"} checked={gamescope} onChange={onGamescope} />
      </PanelSectionRow>
      {!haqengine && (
        <PanelSectionRow>
          <ToggleField
            label={S.perfModel}
            description={S.perfModelInfo}
            bottomSeparator="none"
            checked={profile.performance_mode}
            onChange={(v) => onChange({ performance_mode: v })}
          />
        </PanelSectionRow>
      )}
    </>
  );
}
