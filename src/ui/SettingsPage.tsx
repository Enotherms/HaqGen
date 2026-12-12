import { ConfirmModal, Navigation, showModal, SidebarNavigation } from "@decky/ui";
import { toaster } from "@decky/api";
import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { FaBoxOpen, FaInfoCircle, FaStethoscope, FaTerminal, FaTrashAlt } from "react-icons/fa";
import { getState, launchOption, readLog, resetDefaults, setDebugLog, State } from "../api";
import { copyText } from "../clipboard";
import { describeError, footerLine } from "../logic";
import { S } from "../strings";
import { notifyChanged } from "./events";
import { FlatpakSection } from "./FlatpakSection";
import { InfoContext } from "./info";
import { LaunchSection } from "./LaunchSection";
import { DangerZone, Troubleshooting } from "./MoreSection";
import { Footer, Hint, ThemeStyle } from "./theme";
import { useHaqEngine } from "./useHaqEngine";

export const SETTINGS_ROUTE = "/haqgen-settings";
const SOURCE_URL = "https://github.com/Enotherms/HaqGen";

function toast(body: string) {
  toaster.toast({ title: S.title, body });
}

function Page({ children }: { children: ReactNode }) {
  return <div style={{ maxWidth: 560, paddingBottom: 24 }}>{children}</div>;
}

export function openSettings() {
  Navigation.CloseSideMenus();
  Navigation.Navigate(SETTINGS_ROUTE);
}

/** Settings that are not tied to one profile, on a full page opened from the panel's title bar. */
export function SettingsPage() {
  const [state, setState] = useState<State | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const s = await getState();
      if (mounted.current) setState(s);
    } catch (e) {
      toast(describeError(e));
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    load();
    return () => {
      mounted.current = false;
    };
  }, [load]);

  const changed = useCallback(() => {
    notifyChanged();
    load();
  }, [load]);
  const haqengine = useHaqEngine(changed);

  const onCopy = async () => {
    const text = await launchOption();
    toast((await copyText(text)) ? S.copied : S.copyFailed(text));
  };

  const onShowLog = async () => {
    const text = await readLog(200);
    showModal(
      <ConfirmModal strTitle={S.logTitle} strOKButtonText={S.close} bAlertDialog>
        <pre style={{ fontSize: 12, whiteSpace: "pre-wrap", maxHeight: 360, overflow: "auto" }}>{text || S.logEmpty}</pre>
      </ConfirmModal>
    );
  };

  const onDebugLog = async (on: boolean) => {
    setState((cur) => (cur ? { ...cur, debug_log: on } : cur));
    const r = await setDebugLog(on);
    if (!r.ok) toast(describeError(r.error));
    changed();
  };

  const onReset = async () => {
    const r = await resetDefaults();
    toast(r.ok ? S.resetDone : describeError(r.error));
    changed();
  };

  const pages = [
    { title: S.launchTitle, icon: <FaTerminal />, content: <LaunchSection onCopy={onCopy} /> },
    { title: S.flatpak, icon: <FaBoxOpen />, content: <FlatpakSection /> },
    {
      title: S.troubleshooting,
      icon: <FaStethoscope />,
      content: state ? <Troubleshooting debugLog={state.debug_log ?? false} onDebugLog={onDebugLog} onShowLog={onShowLog} /> : <Hint>{S.loading}</Hint>,
    },
    {
      title: S.resetAndRemove,
      icon: <FaTrashAlt />,
      content: (
        <DangerZone
          haqengine={haqengine}
          onReset={onReset}
          onConfigReset={changed}
          onRemoved={() => {
            changed();
            Navigation.NavigateBack();
          }}
        />
      ),
    },
    {
      title: S.about,
      icon: <FaInfoCircle />,
      content: (
        <Footer
          text={footerLine(state?.plugin_version)}
          linkLabel={S.source}
          onLink={() => {
            Navigation.CloseSideMenus();
            Navigation.NavigateToExternalWeb(SOURCE_URL);
          }}
        />
      ),
    },
  ].map((p) => ({ ...p, content: <Page>{p.content}</Page> }));

  return (
    <InfoContext.Provider value={true}>
      <ThemeStyle />
      <SidebarNavigation title={S.settingsTitle} showTitle pages={pages} />
    </InfoContext.Provider>
  );
}
