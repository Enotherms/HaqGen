import { ConfirmModal, Navigation, PanelSection, PanelSectionRow, showModal } from "@decky/ui";
import { toaster } from "@decky/api";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  deleteProfile,
  getScope,
  getState,
  HaqEngineOption,
  launchOption,
  listGames,
  listProfiles,
  ProfileEntry,
  readLog,
  resetDefaults,
  saveDefault,
  saveProfile,
  ScopeResult,
  setDebugLog,
  setEnabled,
  setFpsCap,
  setEngine,
  setHaqEngineOption,
  setGamescopeCompat,
  setup,
  Settings,
  State,
} from "../api";
import { readCache, writeCache } from "../cache";
import { C } from "../colors";
import { copyText } from "../clipboard";
import {
  creatableGames,
  debounce,
  describeError,
  editTarget,
  layersWarning,
  positionToMultiplier,
  engineMultiplier,
  footerLine,
  restartBanner,
} from "../logic";
import { S } from "../strings";
import { Advanced } from "./Advanced";
import { InfoContext } from "./info";
import { LaunchSection } from "./LaunchSection";
import { DangerZone, ResetConfigButton, Troubleshooting } from "./MoreSection";
import { FlatpakSection } from "./FlatpakSection";
import { useHaqEngine } from "./useHaqEngine";
import { NowPlaying } from "./NowPlaying";
import { loadValue, saveValue } from "./persist";
import { StatusCard } from "./StatusCard";
import { CreateProfile } from "./CreateProfile";
import { ProfilePicker } from "./ProfilePicker";
import { CollapseRow, Footer, SubHeading, ThemeStyle, TopBar } from "./theme";
import { useRunningGame } from "./useRunningGame";

const KEY_INFO = "haqgen.showInfo";
const SOURCE_URL = "https://github.com/Enotherms/HaqGen";
const KEY_PICKED = "haqgen.pickedProfile";
const KEY_ADVANCED = "haqgen.showAdvanced";
const KEY_MORE = "haqgen.showMore";
const DEFAULT_KEY = 0;

function toast(body: string) {
  toaster.toast({ title: S.title, body });
}

function Notice({ text, strong }: { text: string; strong?: boolean }) {
  return (
    <PanelSectionRow>
      <div style={{ fontSize: 13, lineHeight: 1.35, padding: "4px 0", fontWeight: strong ? 600 : 400, color: strong ? C.text : C.danger }}>
        {strong ? text : `⚠ ${text}`}
      </div>
    </PanelSectionRow>
  );
}

export function Panel() {
  const running = useRunningGame();
  const [profiles, setProfiles] = useState<ProfileEntry[]>([{ app_id: null, game: null, label: "Default" }]);
  const [games, setGames] = useState<{ app_id: number; name: string }[]>(readCache().games ?? []);
  const [savedAt, setSavedAt] = useState<number | null>(null);
  const [picked, setPicked] = useState<ProfileEntry | null>(() => {
    try {
      const raw = loadValue(KEY_PICKED);
      const v = raw ? JSON.parse(raw) : null;
      return v && (typeof v.app_id === "number" || v.app_id === null) ? (v as ProfileEntry) : null;
    } catch {
      return null;
    }
  });
  const target = editTarget(running, picked);
  const appId = target.appId;
  const gameName = target.game;
  const isRunning = running !== null;
  const cacheKey = appId ?? DEFAULT_KEY;

  const [state, setState] = useState<State | null>((readCache().state as State) ?? null);
  const [scope, setScope] = useState<ScopeResult | null>(
    () => (readCache().profiles?.[cacheKey] as ScopeResult) ?? null
  );
  const [message, setMessage] = useState<string | null>(null);
  const [restartFor, setRestartFor] = useState<number | null>(null);
  const [showInfo, setShowInfo] = useState(() => loadValue(KEY_INFO) === "1");
  const [showAdvanced, setShowAdvanced] = useState(() => loadValue(KEY_ADVANCED) === "1");
  const [showMore, setShowMore] = useState(() => loadValue(KEY_MORE) === "1");
  const mounted = useRef(true);
  const loaded = useRef<ScopeResult | null>(null);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => saveValue(KEY_INFO, showInfo ? "1" : "0"), [showInfo]);
  useEffect(() => saveValue(KEY_PICKED, picked ? JSON.stringify(picked) : null), [picked]);
  useEffect(() => saveValue(KEY_ADVANCED, showAdvanced ? "1" : "0"), [showAdvanced]);
  useEffect(() => saveValue(KEY_MORE, showMore ? "1" : "0"), [showMore]);

  const refresh = useCallback(async () => {
    try {
      const s = await getState();
      writeCache({ state: s });
      if (mounted.current) setState(s);
    } catch (e) {
      if (mounted.current) setMessage(describeError(e));
    }
  }, []);

  const loadScope = useCallback(async () => {
    try {
      const r = await getScope(appId, gameName);
      loaded.current = r;
      writeCache({ profile: { appId: appId ?? DEFAULT_KEY, value: r } });
      if (mounted.current) setScope(r);
    } catch (e) {
      if (mounted.current) setMessage(describeError(e));
    }
  }, [appId, gameName]);
  const haqengine = useHaqEngine(loadScope);

  const loadProfiles = useCallback(async () => {
    try {
      const list = await listProfiles();
      if (!mounted.current) return;
      setProfiles(list);
      setPicked((cur) => (cur && cur.app_id !== null && !list.some((p) => p.app_id === cur.app_id) ? null : cur));
    } catch {
    }
  }, []);

  useEffect(() => {
    refresh();
    loadProfiles();
    listGames()
      .then((g) => {
        writeCache({ games: g });
        if (mounted.current) setGames(g);
      })
      .catch(() => {});
  }, [refresh, loadProfiles]);

  useEffect(() => {
    if (savedAt === null) return;
    const t = setTimeout(() => setSavedAt(null), 2500);
    return () => clearTimeout(t);
  }, [savedAt]);

  useEffect(() => {
    setScope((readCache().profiles?.[appId ?? DEFAULT_KEY] as ScopeResult) ?? null);
    setRestartFor(null);
    loadScope();
  }, [loadScope, appId]);

  const needsRestart = useCallback(() => {
    if (isRunning && appId !== null) setRestartFor(appId);
  }, [isRunning, appId]);

  const saveActive = useCallback(
    async (s: Settings) => {
      const own = loaded.current?.scope === "game" && appId !== null && gameName !== null;
      const r = own ? await saveProfile(appId!, gameName!, s) : await saveDefault(s);
      if (!mounted.current) return;
      setMessage(r.ok ? null : describeError(r.error));
      if (r.ok) setSavedAt(Date.now());
      await loadScope();
    },
    [appId, gameName, loadScope]
  );
  const debouncedSave = useMemo(() => debounce(saveActive, 300), [saveActive]);
  useEffect(() => () => debouncedSave.flush(), [debouncedSave]);

  const applyMultiplier = useCallback(
    async (position: number) => {
      const multiplier = positionToMultiplier(position);
      const target = loaded.current?.scope === "game" ? appId : null;
      const wasOn = loaded.current?.enabled ?? true;
      const r = await setEnabled(target, multiplier !== null);
      if (multiplier !== null) await saveActive({ multiplier });
      if (multiplier !== null && loaded.current?.engine === "haqengine") await setEngine(target, "haqengine", engineMultiplier(multiplier));
      if (!mounted.current) return;
      if (!r.ok) setMessage(describeError(r.error));
      if (wasOn !== (multiplier !== null)) needsRestart();
      await loadScope();
    },
    [appId, saveActive, needsRestart, loadScope]
  );
  const debouncedMultiplier = useMemo(() => debounce(applyMultiplier, 300), [applyMultiplier]);
  useEffect(() => () => debouncedMultiplier.flush(), [debouncedMultiplier]);

  const onMultiplier = (position: number) => {
    const multiplier = positionToMultiplier(position);
    setScope((s) =>
      s ? { ...s, enabled: multiplier !== null, profile: { ...s.profile, multiplier: multiplier ?? s.profile.multiplier } } : s
    );
    debouncedMultiplier(position);
  };

  const onChange = (s: Settings) => {
    setScope((cur) => (cur ? { ...cur, profile: { ...cur.profile, ...s } as ScopeResult["profile"] } : cur));
    debouncedSave(s);
  };

  const onSaveForGame = async () => {
    if (appId === null || gameName === null) return;
    const r = await saveProfile(appId, gameName, {});
    if (!r.ok) setMessage(describeError(r.error));
    needsRestart();
    await loadScope();
    await loadProfiles();
  };

  const onCreate = async (g: { app_id: number; name: string }) => {
    const r = await saveProfile(g.app_id, g.name, {});
    if (!mounted.current) return;
    if (!r.ok) {
      setMessage(describeError(r.error));
      return;
    }
    toast(S.created(g.name));
    await loadProfiles();
    setPicked({ app_id: g.app_id, game: g.name, label: g.name });
  };

  const onUseDefault = async () => {
    if (appId === null || gameName === null) return;
    const r = await deleteProfile(appId, gameName);
    if (!r.ok) setMessage(describeError(r.error));
    needsRestart();
    if (!isRunning) setPicked(null);
    await loadScope();
    await loadProfiles();
  };

  const onGamescope = async (on: boolean) => {
    setScope((cur) => (cur ? { ...cur, gamescope_compat: on } : cur));
    const target = scope?.scope === "game" ? appId : null;
    const r = await setGamescopeCompat(target, on);
    if (!mounted.current) return;
    if (!r.ok) setMessage(describeError(r.error));
    needsRestart();
    await loadScope();
  };

  const onFpsCap = async (cap: number) => {
    setScope((cur) => (cur ? { ...cur, fps_cap: cap } : cur));
    const target = loaded.current?.scope === "game" ? appId : null;
    const r = await setFpsCap(target, cap);
    if (!mounted.current) return;
    if (!r.ok) setMessage(describeError(r.error));
    else setSavedAt(Date.now());
    needsRestart();
    await loadScope();
  };

  const onEngine = async (engine: "lsfg" | "haqengine") => {
    setScope((cur) => (cur ? { ...cur, engine } : cur));
    const target = loaded.current?.scope === "game" ? appId : null;
    const r = await setEngine(target, engine, engineMultiplier(scope?.profile.multiplier ?? 2));
    if (!mounted.current) return;
    if (!r.ok) setMessage(describeError(r.error));
    else setSavedAt(Date.now());
    needsRestart();
    await loadScope();
  };

  const onHaqEngineOption = async (name: HaqEngineOption, value: boolean | number) => {
    setScope((cur) => (cur ? { ...cur, haqengine_options: { ...cur.haqengine_options, [name]: value } } : cur));
    const target = loaded.current?.scope === "game" ? appId : null;
    const r = await setHaqEngineOption(target, name, value);
    if (!mounted.current) return;
    if (!r.ok) setMessage(describeError(r.error));
    else setSavedAt(Date.now());
    needsRestart();
    await loadScope();
  };

  const onDebugLog = async (on: boolean) => {
    setState((cur) => (cur ? { ...cur, debug_log: on } : cur));
    const r = await setDebugLog(on);
    if (!mounted.current) return;
    if (!r.ok) setMessage(describeError(r.error));
    needsRestart();
    await refresh();
  };

  const onCopy = async () => {
    const text = await launchOption();
    toast((await copyText(text)) ? S.copied : S.copyFailed(text));
  };

  const onShowLog = async () => {
    const text = await readLog(200);
    showModal(
      <ConfirmModal strTitle={S.logTitle} strOKButtonText={S.close} bAlertDialog>
        <pre style={{ fontSize: 11, whiteSpace: "pre-wrap", maxHeight: 360, overflow: "auto" }}>{text || S.logEmpty}</pre>
      </ConfirmModal>
    );
  };

  const onReset = async () => {
    const r = await resetDefaults();
    toast(r.ok ? S.resetDone : describeError(r.error));
    needsRestart();
    setPicked(null);
    await loadScope();
    await loadProfiles();
    await refresh();
  };

  const onSetup = async () => {
    const r = await setup();
    if (!mounted.current) return;
    setMessage(r.ok ? null : describeError(r.error, r.detail));
    if (r.ok) toast(S.setupDone);
    await refresh();
    await loadScope();
  };

  if (!state) {
    return (
      <PanelSection>
        <PanelSectionRow>{message ?? S.loading}</PanelSectionRow>
      </PanelSection>
    );
  }

  const notice = message ?? state.error ?? scope?.error ?? null;
  if (!(state.installed && state.dll_found && state.launcher_installed)) {
    return (
      <>
        <ThemeStyle />
        <StatusCard state={state} notice={notice} onSetup={onSetup} />
      </>
    );
  }
  const banner = restartFor !== null && restartFor === appId && gameName ? restartBanner(gameName) : null;

  const reloadAll = async () => {
    setMessage(null);
    await refresh();
    await loadScope();
    await loadProfiles();
  };

  return (
    <InfoContext.Provider value={showInfo}>
      <ThemeStyle />
      <PanelSection>
        <TopBar
          status={S.ready}
          warning={layersWarning(state.other_layers ?? [])}
          infoOn={showInfo}
          onInfo={() => setShowInfo((v) => !v)}
          infoLabel={showInfo ? S.hideInfo : S.showInfo}
        />
        {notice && <Notice text={notice} />}
        {state.error && <ResetConfigButton onDone={reloadAll} />}
        {banner && <Notice strong text={`⟳ ${banner}`} />}
      </PanelSection>
      {scope && (
        <PanelSection title={S.frameGen}>
          <NowPlaying
            scope={scope}
            running={isRunning}
            saved={savedAt !== null}
            picker={
              <ProfilePicker
                profiles={profiles}
                selected={picked?.app_id ?? null}
                locked={null}
                onSelect={(entry) => setPicked(entry.app_id === null ? null : entry)}
              />
            }
            create={<CreateProfile games={creatableGames(games, profiles)} onCreate={onCreate} />}
            onMultiplier={onMultiplier}
            onChange={onChange}
            onFpsCap={onFpsCap}
            onEngine={onEngine}
            onHaqEngineOption={onHaqEngineOption}
            haqengine={haqengine}
            onSaveForGame={onSaveForGame}
            onUseDefault={onUseDefault}
          />
        </PanelSection>
      )}
      <PanelSection title={S.sectionLaunch}>
        <LaunchSection onCopy={onCopy} />
      </PanelSection>
      <PanelSection title={S.sectionSettings}>
        <CollapseRow label={S.advanced} open={showAdvanced} onToggle={() => setShowAdvanced((v) => !v)} />
        {showAdvanced && scope && (
          <>
            <Advanced profile={scope.profile} onChange={onChange} gamescope={scope.gamescope_compat} onGamescope={onGamescope} />
            <SubHeading>{S.flatpak}</SubHeading>
            <FlatpakSection />
          </>
        )}
        <CollapseRow label={S.troubleshooting} open={showMore} onToggle={() => setShowMore((v) => !v)} />
        {showMore && (
          <>
            <Troubleshooting debugLog={state.debug_log ?? false} onDebugLog={onDebugLog} onShowLog={onShowLog} onConfigReset={reloadAll} />
            <SubHeading danger>{S.resetAndRemove}</SubHeading>
            <DangerZone
              haqengine={haqengine}
              onReset={onReset}
              onRemoved={async () => {
                needsRestart();
                setPicked(null);
                await reloadAll();
              }}
            />
          </>
        )}
      </PanelSection>
      <PanelSection>
        <Footer
          text={footerLine(state.plugin_version)}
          linkLabel={S.source}
          onLink={() => {
            Navigation.CloseSideMenus();
            Navigation.NavigateToExternalWeb(SOURCE_URL);
          }}
        />
      </PanelSection>
    </InfoContext.Provider>
  );
}
