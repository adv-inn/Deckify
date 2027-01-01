import { PanelSection, PanelSectionRow } from "@decky/ui";
import { QRCodeSVG } from "qrcode.react";
import { ActionRow, TextRow } from "./ui";

export interface Setup {
  title: string;
  url: string;
}

interface PhoneSetupProps {
  setup: Setup;
  onCancel: () => void;
}

/** Hands a task over to the phone, where typing and signing in is easier. */
export function PhoneSetup({ setup, onCancel }: PhoneSetupProps) {
  return (
    <PanelSection>
      <TextRow title={setup.title}>
        Scan this code with your phone on the same Wi-Fi. Your browser will warn about the certificate. It is your own
        device, so choose to continue.
      </TextRow>
      <PanelSectionRow>
        <div style={{ display: "flex", justifyContent: "center", padding: "4px 0 12px" }}>
          <QRCodeSVG value={setup.url} size={200} marginSize={3} style={{ borderRadius: 4 }} />
        </div>
      </PanelSectionRow>
      <ActionRow onClick={onCancel}>Cancel</ActionRow>
    </PanelSection>
  );
}
