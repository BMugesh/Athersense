import React, { useCallback, useState } from "react";
import type {
  ConceptId,
  SavedCameraPose,
  SimulationConfig,
  SimulationState,
} from "../../simulation/types";
import { Simulation3DView } from "./Simulation3DView";
import { Simulation2DView } from "./Simulation2DView";

interface SimulationStageProps {
  simState: SimulationState;
  config: SimulationConfig;
  focusedMode: boolean;
  reducedMotion: boolean;
  savedCameraPoseRef: React.MutableRefObject<SavedCameraPose | null>;
  onSelectConcept: (concept: ConceptId) => void;
  onResetCamera: () => void;
  onForce2DFallback: () => void;
}

export const SimulationStage: React.FC<SimulationStageProps> = ({
  simState,
  config,
  focusedMode,
  reducedMotion,
  savedCameraPoseRef,
  onSelectConcept,
  onResetCamera,
  onForce2DFallback,
}) => {
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  const handleWebGLError = useCallback(() => {
    setWebglUnavailable(true);
    onForce2DFallback();
  }, [onForce2DFallback]);

  if (config.viewMode === "2d" || webglUnavailable) {
    return (
      <>
        <Simulation2DView
          simState={simState}
          config={config}
          reducedMotion={reducedMotion}
          onSelectConcept={onSelectConcept}
        />
        {webglUnavailable && (
          <div
            className="glass-pill mono"
            style={{
              position: "absolute",
              top: 82,
              left: "50%",
              transform: "translateX(-50%)",
              zIndex: 24,
              padding: "5px 12px",
              borderRadius: "999px",
              fontSize: "11px",
              color: "#E8BB70",
            }}
          >
            WebGL unavailable — active in 2D top-down fallback mode
          </div>
        )}
      </>
    );
  }

  return (
    <Simulation3DView
      simState={simState}
      config={config}
      focusedMode={focusedMode}
      reducedMotion={reducedMotion}
      savedPoseRef={savedCameraPoseRef}
      onSelectConcept={onSelectConcept}
      onResetCamera={onResetCamera}
      onWebGLError={handleWebGLError}
    />
  );
};
