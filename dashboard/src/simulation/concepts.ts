import type { ConceptId, StoryStepId } from "./types";

export interface ConceptExplanation {
  id: ConceptId;
  title: string;
  color: string;
  plainLanguage: string;
  technicalNote: string;
}

export const CONCEPT_EXPLANATIONS: Record<ConceptId, ConceptExplanation> = {
  direct: {
    id: "direct",
    title: "Direct Signal",
    color: "#55D9E8",
    plainLanguage:
      "Direct signal: The wireless signal travels straight from the transmitter to the receiver.",
    technicalNote:
      "Line-of-Sight (LoS) propagation exhibits minimal excess delay and serves as the baseline reference for range and Doppler timing.",
  },
  reflected: {
    id: "reflected",
    title: "Reflected Signal",
    color: "#568DFF",
    plainLanguage:
      "Reflected signal: The signal reaches the receiver after bouncing off a surface.",
    technicalNote:
      "Non-Line-of-Sight (NLoS) specular multipath off building facades introduces geometric path elongation and angle-of-arrival shifts.",
  },
  obstruction: {
    id: "obstruction",
    title: "Obstruction",
    color: "#E57D78",
    plainLanguage:
      "Obstruction: An object blocks the direct path, changing the signal received.",
    technicalNote:
      "Urban shadowing attenuates the direct ray, increasing delay spread and forcing reliance on reflected paths or secondary receivers.",
  },
  tracking: {
    id: "tracking",
    title: "Object Tracking",
    color: "#71E6AE",
    plainLanguage:
      "Object tracking: The system studies signal changes to estimate where an object is and how it moves.",
    technicalNote:
      "Range-Doppler and arrival-angle measurements are filtered over time (EKF) to infer position, velocity, and predicted motion under uncertainty.",
  },
  fusion: {
    id: "fusion",
    title: "Sensor Fusion",
    color: "#71E6AE",
    plainLanguage:
      "Sensor fusion: Multiple sensors combine their observations to produce a more reliable estimate.",
    technicalNote:
      "Two perspectives. One clearer picture — fusing spatially separated receivers reduces geometric dilution of precision and bridges single-link blind spots.",
  },
};

export interface StoryStepInfo {
  step: StoryStepId;
  label: string;
  title: string;
  description: string;
  highlightConcept: ConceptId;
  requiresSecondReceiver?: boolean;
}

export const STORY_STEPS: StoryStepInfo[] = [
  {
    step: 1,
    label: "STEP 1 · NORMAL COMMUNICATION",
    title: "gNB_primary serves UAV_01 over LoS",
    description:
      "A clean 28 GHz line-of-sight beam links gNB_primary and the drone while monostatic and bistatic ISAC waves monitor surroundings.",
    highlightConcept: "direct",
  },
  {
    step: 2,
    label: "STEP 2 · ENVIRONMENTAL OBSTRUCTION",
    title: "Munich urban structure enters path",
    description:
      "As the UAV crosses behind city geometry, the direct ray attenuates and specular reflections can no longer guarantee link margin.",
    highlightConcept: "obstruction",
  },
  {
    step: 3,
    label: "STEP 3 · AI PREDICTION",
    title: "Causal model anticipates blockage ahead",
    description:
      "Combining 1 s sliding channel telemetry with forward-ray geometry, the predictor estimates blockage probability before outage occurs.",
    highlightConcept: "tracking",
  },
  {
    step: 4,
    label: "STEP 4 · INTELLIGENT DECISION",
    title: "Hierarchical agents & safety gate adjudicate",
    description:
      "Level 1 specialists, coordination, and the deterministic Safety Gate evaluate gNB_backup viability before authorizing any switch.",
    highlightConcept: "fusion",
    requiresSecondReceiver: true,
  },
  {
    step: 5,
    label: "STEP 5 · SIGNAL REDIRECTION",
    title: "Active beam shifts cleanly to gNB_backup",
    description:
      "The obstructed primary path fades while gNB_backup illuminates and establishes a protected communication link with the UAV.",
    highlightConcept: "fusion",
    requiresSecondReceiver: true,
  },
  {
    step: 6,
    label: "STEP 6 · VERIFICATION",
    title: "Counterfactual verifier confirms gain",
    description:
      "Post-action SNR is audited against the counterfactual no-switch baseline to verify that the recovery improved real connectivity.",
    highlightConcept: "tracking",
    requiresSecondReceiver: true,
  },
];
