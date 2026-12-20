import { EndpointsDialog } from "./EndpointsDialog";
import { NewRunDialog } from "./NewRunDialog";
import { dialogs, useDialogs } from "./store";

/** Renders the dialogs the shell has opened. Loaded on demand, the first time one is opened. */
export default function DialogHost() {
  const { newRun, endpoints } = useDialogs();
  return (
    <>
      {newRun ? (
        <NewRunDialog
          key={newRun.id}
          from={newRun.from}
          onCreated={newRun.onCreated}
          onClosed={() => dialogs.closeNewRun(newRun.id)}
        />
      ) : null}
      {endpoints ? (
        <EndpointsDialog
          key={endpoints.id}
          onChange={endpoints.onChange}
          onClosed={() => dialogs.closeEndpoints(endpoints.id)}
        />
      ) : null}
    </>
  );
}
