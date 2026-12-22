import { useCallback, useEffect, useRef, useState } from "react";
import type { Api } from "../lib/api";
import { fmtMetres } from "../lib/format";
import { LIVE_STATUSES, STATUS_LABEL } from "../lib/status";
import { scoreWords } from "./scorecardLogic";
import { appendMessages, emptyTrace, type TraceModel } from "./traceModel";
import type {
  Design,
  EvalReplay,
  Flight,
  FlightsPart,
  HeldOutFlight,
  Message,
  MessagesPart,
  Paths,
  RunMeta,
  RunState,
  Scorecard,
} from "./types";

export interface RunData {
  meta: RunMeta;
  /** performance.now() when `meta` arrived: a live run's elapsed time counts on from here. */
  metaAt: number;
  design: Design;
  flights: Flight[];
  scorecard: Scorecard | null;
  evalReplays: EvalReplay[];
  heldOut: HeldOutFlight[];
  paths: Paths | null;
}

/** What the 3D view is fed once the paths request has answered (it draws trails from the paths, or from the flights when there are none). */
export interface PlateFeed {
  paths?: Paths;
  flights: Flight[];
}

export const flightsSignature = (flights: readonly Flight[]): string =>
  JSON.stringify(flights.map((f) => [f.index, f.x_land_m, f.structural_failure, f.wind]));

const isLive = (status: string) => LIVE_STATUSES.has(status);

/**
 * The page's data: the state it opened with, kept current by the run's stream (meta, design, flights, messages), the paths request,
 * and the words the polite live region says. The stream reconnects by itself; messages it missed are filled from `state`.
 */
export function useRunData(runId: string, initial: RunState, api: Api) {
  const [data, setData] = useState<RunData>(() => ({
    meta: initial.meta,
    metaAt: performance.now(),
    design: initial.design,
    flights: initial.flights || [],
    scorecard: initial.scorecard || null,
    evalReplays: initial.eval_replays || [],
    heldOut: initial.held_out || [],
    paths: null,
  }));
  const dataRef = useRef(data);
  const commit = useCallback((patch: Partial<RunData>) => {
    dataRef.current = { ...dataRef.current, ...patch };
    setData(dataRef.current);
  }, []);

  const [trace, setTrace] = useState<TraceModel>(() =>
    appendMessages(emptyTrace(), initial.messages || []),
  );
  const traceRef = useRef(trace);
  /** Bumps when the stream restarts the trace from scratch, so nothing stays open from the old one. */
  const [epoch, setEpoch] = useState(0);
  const [connLost, setConnLost] = useState(false);
  const [announcement, setAnnouncement] = useState("");
  const [stopRequested, setStopRequestedState] = useState(false);
  const stopRef = useRef(false);
  const setStopRequested = useCallback((on: boolean) => {
    stopRef.current = on;
    setStopRequestedState(on);
  }, []);
  /** The paths request has answered once (or failed): the header stops reserving room for the reference figure. */
  const [settled, setSettled] = useState(false);
  const [plateFeed, setPlateFeed] = useState<PlateFeed | null>(null);

  const alive = useRef(true);
  const paths = useRef({ busy: false, again: false, gone: false });
  const flightsSig = useRef(flightsSignature(initial.flights || []));
  const announced = useRef(!!scoreWords(initial.scorecard || null, fmtMetres));
  const lastStatus = useRef(initial.meta.status);

  const announce = useCallback((text: string) => {
    if (alive.current && text) setAnnouncement(text);
  }, []);

  const refreshPaths = useCallback(async () => {
    if (!alive.current) return;
    const p = paths.current;
    if (p.gone) {
      setPlateFeed({ flights: dataRef.current.flights });
      return;
    }
    if (p.busy) {
      p.again = true;
      return;
    }
    p.busy = true;
    try {
      // a request that arrived while one was in flight runs once more afterwards, so the newest flights are in
      do {
        p.again = false;
        try {
          const got = (await api.paths(runId)) as Paths;
          if (!alive.current) return;
          commit({ paths: got }); // the reference score arrives with the paths
          setPlateFeed({ paths: got, flights: dataRef.current.flights });
        } catch (e) {
          const status =
            e && typeof e === "object" && "status" in e ? (e as { status: number }).status : 0;
          if (status === 404 || status === 405) p.gone = true;
          // no paths endpoint (or it failed): the plate draws trails from the individual flights
          if (alive.current) setPlateFeed({ flights: dataRef.current.flights });
        }
        if (alive.current) setSettled(true);
      } while (p.again && alive.current && !p.gone);
    } finally {
      p.busy = false;
    }
  }, [api, runId, commit]);

  useEffect(() => {
    alive.current = true;
    const setModel = (m: TraceModel) => {
      traceRef.current = m;
      setTrace(m);
    };
    const reset = (list: readonly Message[]) => {
      setModel(appendMessages(emptyTrace(), list));
      setEpoch((e) => e + 1);
    };
    const append = (start: number, list: readonly Message[]) => {
      const have = traceRef.current.n;
      if (start > have) {
        // we missed messages: take the full state once, rebuild once
        api
          .state(runId)
          .then((s) => {
            if (alive.current) reset(s.messages || []);
          })
          .catch(() => {});
        return;
      }
      const fresh = start < have ? list.slice(have - start) : list;
      if (fresh.length) setModel(appendMessages(traceRef.current, fresh));
    };

    const applyFlights = (part: FlightsPart) => {
      const cur = dataRef.current;
      const flights = part.flights || cur.flights;
      const scorecard = part.scorecard !== undefined ? part.scorecard : cur.scorecard;
      commit({
        flights,
        scorecard,
        evalReplays: part.eval_replays || cur.evalReplays,
        heldOut: part.held_out || cur.heldOut,
      });
      const words = scoreWords(scorecard, fmtMetres);
      if (!announced.current && words) {
        announced.current = true;
        announce(words);
      }
      const sig = flightsSignature(flights);
      if (sig !== flightsSig.current) {
        flightsSig.current = sig;
        void refreshPaths();
      }
    };

    const applyMeta = (meta: RunMeta) => {
      commit({ meta, metaAt: performance.now() });
      if (stopRef.current && !isLive(meta.status)) setStopRequested(false);
      if (lastStatus.current !== meta.status) {
        lastStatus.current = meta.status;
        const lead = scoreWords(dataRef.current.scorecard, fmtMetres);
        if (lead) announced.current = true;
        announce(`${STATUS_LABEL[meta.status] || meta.status}.${lead ? " " + lead : ""}`);
      }
    };

    void refreshPaths();
    const close = api.stream(runId, traceRef.current.n, {
      // the stream's meta is the run's whole meta (a superset of what the runs list carries)
      meta: (m) => {
        setConnLost(false);
        applyMeta(m as unknown as RunMeta);
      },
      design: (d) => {
        setConnLost(false);
        commit({ design: d as Design });
      },
      flights: (f) => {
        setConnLost(false);
        applyFlights(f);
      },
      messages: (d: MessagesPart) => {
        setConnLost(false);
        if (d.reset) reset(d.messages || []);
        else append(d.start, d.messages || []);
      },
      error: () => setConnLost(true),
    });
    return () => {
      alive.current = false;
      close();
    };
  }, [api, runId, commit, refreshPaths, announce, setStopRequested]);

  return {
    data,
    trace,
    epoch,
    connLost,
    announcement,
    stopRequested,
    setStopRequested,
    settled,
    plateFeed,
    announce,
  };
}
