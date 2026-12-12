import { definePlugin, routerHook } from "@decky/api";
import { HaqGenIcon } from "./icon";
import { Panel } from "./ui/Panel";
import { SETTINGS_ROUTE, SettingsPage } from "./ui/SettingsPage";
import { TitleView } from "./ui/TitleView";

export default definePlugin(() => {
  routerHook.addRoute(SETTINGS_ROUTE, SettingsPage, { exact: true });
  return {
    name: "HaqGen",
    titleView: <TitleView />,
    content: <Panel />,
    icon: <HaqGenIcon />,
    onDismount() {
      routerHook.removeRoute(SETTINGS_ROUTE);
    },
  };
});
