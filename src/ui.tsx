import { ButtonItem, PanelSectionRow } from "@decky/ui";
import { toaster } from "@decky/api";
import type { ReactNode } from "react";
import type { Result } from "./backend";

export const deckifyIcon = (
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" width="1em" height="1em" aria-hidden="true">
    <g fill="none" stroke="#13DE9A" transform="matrix(1 0 -.085 1 5.44 0)">
      <path strokeWidth="18" d="M15 20H61a44 44 0 0 1 0 88H15" />
      <g strokeLinecap="round">
        <path strokeWidth="14" d="M22 46Q50 39 78 52" />
        <path strokeWidth="13" d="M22 67Q46 60 69 72" />
        <path strokeWidth="12" d="M22 87Q39 81 56 89" />
      </g>
    </g>
  </svg>
);

/** Steam's colours for labels and descriptions. Bare text in the panel is much darker. */
export const LABEL = "#dcdedf";
export const DESCRIPTION = "#b8bcbf";

export function notify(body: string) {
  toaster.toast({ title: "Deckify", body, duration: 5000, icon: deckifyIcon });
}

/** Waits for a backend call and tells the user if it failed. */
export async function run<T extends Result>(call: Promise<T>): Promise<T | null> {
  try {
    const result = await call;
    if (result.ok) return result;
    notify(result.error ?? "Something went wrong");
  } catch (error) {
    notify(String(error));
  }
  return null;
}

interface TextRowProps {
  title: string;
  children: ReactNode;
}

/** Plain text. Steam's Field leaves too little room for a sentence. */
export function TextRow({ title, children }: TextRowProps) {
  return (
    <PanelSectionRow>
      <div style={{ padding: "10px 0", lineHeight: 1.4 }}>
        <div style={{ marginBottom: 4, color: LABEL, fontWeight: 700 }}>{title}</div>
        <div style={{ color: DESCRIPTION, fontSize: "0.9em" }}>{children}</div>
      </div>
    </PanelSectionRow>
  );
}

interface ActionRowProps {
  label?: string;
  description?: string;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}

export function ActionRow({ children, ...props }: ActionRowProps) {
  return (
    <PanelSectionRow>
      <ButtonItem layout="below" {...props}>
        {children}
      </ButtonItem>
    </PanelSectionRow>
  );
}
