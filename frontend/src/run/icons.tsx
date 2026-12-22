import type { ReactNode } from "react";

function Icon({ size = 14, children }: { size?: number; children: ReactNode }) {
  return (
    <svg
      className="ico"
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

export const BackIcon = () => (
  <Icon>
    <path d="M10 3 5 8l5 5" />
  </Icon>
);
export const PlayIcon = () => (
  <Icon>
    <path d="M5 3.2v9.6L13 8z" fill="currentColor" />
  </Icon>
);
export const PauseIcon = () => (
  <Icon>
    <path d="M5.5 3.5v9M10.5 3.5v9" />
  </Icon>
);
export const RestartIcon = () => (
  <Icon>
    <path d="M3.5 3.5v4h4" />
    <path d="M3.8 7.5A5 5 0 1 1 5 11.6" />
  </Icon>
);
export const CopyIcon = () => (
  <Icon>
    <rect x="5.5" y="5.5" width="8" height="8" rx="1" />
    <path d="M10.5 3.5v-.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h.5" />
  </Icon>
);
export const CheckIcon = () => (
  <Icon>
    <path d="M3 8.5l3.2 3L13 4.5" />
  </Icon>
);
export const StopIcon = () => (
  <Icon>
    <rect x="3.5" y="3.5" width="9" height="9" rx="1" fill="currentColor" />
  </Icon>
);
export const RotateIcon = () => (
  <Icon>
    <path d="M13 8a5 5 0 1 1-1.6-3.7" />
    <path d="M13 2.5v3h-3" />
  </Icon>
);
export const ResetIcon = () => (
  <Icon>
    <circle cx="8" cy="8" r="2.2" />
    <path d="M8 1.5v2.3M8 12.2v2.3M1.5 8h2.3M12.2 8h2.3" />
  </Icon>
);
export const WindIcon = () => (
  <Icon>
    <path d="M2 6h7a2 2 0 1 0-2-2M2 10h9a2 2 0 1 1-2 2" />
  </Icon>
);
/** A wing section with its spar and ribs showing. */
export const XrayIcon = () => (
  <Icon>
    <path d="M1.5 9.5C2.5 5.5 8 4.5 14.5 10.5 9 11.5 3 12 1.5 9.5Z" />
    <path d="M5 6.7v4.4M8.5 7v4.2" />
  </Icon>
);
export const PartsIcon = () => (
  <Icon>
    <path d="M7 4h7M7 8h7M7 12h7" />
    <path d="M2.5 3h2v2h-2zM2.5 7h2v2h-2zM2.5 11h2v2h-2z" />
  </Icon>
);
export const ChevronIcon = () => (
  <Icon size={12}>
    <path d="M6 3.5 10.5 8 6 12.5" />
  </Icon>
);
export const ExpandIcon = () => (
  <Icon>
    <path d="M9.5 2.5h4v4M13.5 2.5 9 7M6.5 13.5h-4v-4M2.5 13.5 7 9" />
  </Icon>
);
export const CollapseIcon = () => (
  <Icon>
    <path d="M13.5 6.5h-4v-4M9.5 6.5l4.5-4.5M2.5 9.5h4v4M6.5 9.5 2 14" />
  </Icon>
);
export const LinkIcon = () => (
  <Icon size={12}>
    <path d="M9.5 3H13v3.5M13 3 7.5 8.5M11 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h2.5" />
  </Icon>
);
export const PassIcon = () => (
  <svg
    className="ico"
    width="12"
    height="12"
    viewBox="0 0 12 12"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.6"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M2 6.3l2.6 2.6L10 3.3" />
  </svg>
);
export const FailIcon = () => (
  <svg
    className="ico"
    width="12"
    height="12"
    viewBox="0 0 12 12"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.6"
    strokeLinecap="round"
    aria-hidden="true"
  >
    <path d="M2.5 2.5l7 7M9.5 2.5l-7 7" />
  </svg>
);
