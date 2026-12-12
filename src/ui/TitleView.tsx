import { DialogButton, staticClasses } from "@decky/ui";
import { FaCog } from "react-icons/fa";
import { S } from "../strings";
import { openSettings } from "./SettingsPage";

/** The panel's title with a button to the full settings page, like Decky's own title bar. */
export function TitleView() {
  return (
    <div className={staticClasses.Title} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%", paddingTop: 0 }}>
      <div>{S.title}</div>
      <DialogButton
        aria-label={S.openSettings}
        onClick={openSettings}
        style={{ width: 40, minWidth: 40, height: 40, minHeight: 40, padding: 0, display: "flex", alignItems: "center", justifyContent: "center" }}
      >
        <FaCog aria-hidden />
      </DialogButton>
    </div>
  );
}
