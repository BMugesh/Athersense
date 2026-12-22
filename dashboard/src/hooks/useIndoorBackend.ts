import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../services/api/client";
import {
  getIndoorCatalog,
  getIndoorState,
  resetIndoorSimulation,
  stepIndoorSimulation,
  updateIndoorConfig,
} from "../services/api/indoor";
import type { IndoorCatalogResponse, IndoorStateResponse } from "../types/indoor";

export interface IndoorBackendHookState {
  catalog: IndoorCatalogResponse | null;
  state: IndoorStateResponse | null;
  loading: boolean;
  busy: boolean;
  available: boolean;
  probed: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  reset: (opts: Parameters<typeof resetIndoorSimulation>[0]) => Promise<void>;
  step: (steps?: number) => Promise<void>;
  configure: (opts: Parameters<typeof updateIndoorConfig>[0]) => Promise<void>;
  clearError: () => void;
}

export function useIndoorBackend(active: boolean): IndoorBackendHookState {
  const [catalog, setCatalog] = useState<IndoorCatalogResponse | null>(null);
  const [state, setState] = useState<IndoorStateResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [available, setAvailable] = useState(false);
  const [probed, setProbed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const normalizeErr = (err: unknown): string => {
    if (err instanceof ApiError) return err.message;
    if (err instanceof Error) return err.message;
    return String(err);
  };

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [cat, st] = await Promise.all([getIndoorCatalog(), getIndoorState()]);
      setCatalog(cat);
      setState(st);
      setAvailable(true);
      setProbed(true);
      setError(null);
    } catch (err) {
      setAvailable(false);
      setProbed(true);
      setError(normalizeErr(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    let mounted = true;
    (async () => {
      setLoading(true);
      try {
        const [cat, st] = await Promise.all([getIndoorCatalog(), getIndoorState()]);
        if (!mounted) return;
        setCatalog(cat);
        setState(st);
        setAvailable(true);
        setProbed(true);
        setError(null);
      } catch (err) {
        if (!mounted) return;
        setAvailable(false);
        setProbed(true);
        setError(normalizeErr(err));
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, [active]);

  const reset = useCallback(async (opts: Parameters<typeof resetIndoorSimulation>[0]) => {
    setBusy(true);
    try {
      const st = await resetIndoorSimulation(opts);
      setState(st);
      setAvailable(true);
      setError(null);
    } catch (err) {
      setError(normalizeErr(err));
    } finally {
      setBusy(false);
    }
  }, []);

  const step = useCallback(async (steps = 1) => {
    setBusy(true);
    try {
      const st = await stepIndoorSimulation(steps);
      setState(st);
      setAvailable(true);
      setError(null);
    } catch (err) {
      setError(normalizeErr(err));
    } finally {
      setBusy(false);
    }
  }, []);

  const configure = useCallback(async (opts: Parameters<typeof updateIndoorConfig>[0]) => {
    setBusy(true);
    try {
      const st = await updateIndoorConfig(opts);
      setState(st);
      setAvailable(true);
      setError(null);
    } catch (err) {
      setError(normalizeErr(err));
    } finally {
      setBusy(false);
    }
  }, []);

  const clearError = useCallback(() => setError(null), []);

  return {
    catalog,
    state,
    loading,
    busy,
    available,
    probed,
    error,
    refresh,
    reset,
    step,
    configure,
    clearError,
  };
}
