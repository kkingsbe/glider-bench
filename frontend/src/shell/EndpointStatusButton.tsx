import { useQuery } from "@tanstack/react-query";
import api from "../legacy/api.js";
import {
  ENDPOINT_STATUS_KEY,
  endpointStatusView,
  fetchEndpointStatus,
  lastUsedEndpoint,
  type EndpointStatus,
} from "../lib/endpointStatus";

export function EndpointStatusButton({ onClick }: { onClick: () => void }) {
  const { data, isError } = useQuery({
    queryKey: ENDPOINT_STATUS_KEY,
    queryFn: () => fetchEndpointStatus(api, lastUsedEndpoint),
    retry: false,
    refetchOnWindowFocus: false,
    // Poll only while the tab is visible.
    refetchInterval: () => (document.hidden ? false : 30_000),
  });
  const status: EndpointStatus = isError ? { kind: "unreachable" } : (data ?? { kind: "checking" });
  const view = endpointStatusView(status);
  return (
    <button
      id="ep-status"
      className={view.className}
      type="button"
      title={view.title}
      onClick={onClick}
    >
      <i className="dot" aria-hidden="true"></i>
      <span>{view.label}</span>
    </button>
  );
}
