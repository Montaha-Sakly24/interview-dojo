// Mirrors the backend's Pydantic response models (backend/src/dojo/**/schemas.py).

export type Page<T> = { items: T[]; total: number; offset: number; limit: number };

export type TokenPair = { access_token: string; refresh_token: string; token_type: string };

export type User = {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
};

export type CandidateProfile = {
  full_name: string | null;
  headline: string | null;
  seniority: string;
  skills: string[];
  soft_skills: string[];
  experiences: { title: string; organization: string | null; summary: string }[];
  education: { degree: string; institution: string | null; year: string | null }[];
  languages: string[];
};

export type Document = {
  id: string;
  filename: string;
  content_type: string;
  profile: CandidateProfile | null;
  analyzed_at: string | null;
  created_at: string;
};

export type JobRequirements = {
  role: string;
  seniority: string;
  required_skills: string[];
  nice_to_have_skills: string[];
  responsibilities: string[];
  interview_focus: string[];
};

export type JobOffer = {
  id: string;
  title: string;
  company: string | null;
  description: string;
  requirements: JobRequirements | null;
  analyzed_at: string | null;
  created_at: string;
  updated_at: string;
};

export const CRITERIA = ["relevance", "depth", "structure", "communication"] as const;
export type Criterion = (typeof CRITERIA)[number];

export type Evaluation = {
  scores: Record<Criterion, number>;
  strengths: string[];
  weaknesses: string[];
  needs_follow_up: boolean;
  overall: number;
};

export type Turn = {
  position: number;
  topic: string;
  question: string;
  is_follow_up: boolean;
  answer: string | null;
  evaluation: Evaluation | null;
  feedback: { feedback: string; tips: string[] } | null;
  skills: string[];
  delivery: TurnDelivery | null;
  answered_at: string | null;
};

export type TurnDelivery = {
  words: number;
  speaking_seconds: number;
  wpm: number | null;
  filler_count: number;
  fillers_per_minute: number | null;
  long_pauses: number;
  longest_pause: number;
};

export type Transcription = { text: string; language: Language; duration: number; delivery: TurnDelivery | null };

export type InterviewStatus = "in_progress" | "completed" | "cancelled";

export type InterviewType = "mixed" | "technical" | "behavioral" | "hr" | "situational";
export type Difficulty = "beginner" | "intermediate" | "advanced";
export type InterviewMode = "practice" | "realistic" | "timed";
export type Language = "en" | "fr";

export type RoleTemplate = {
  id: string;
  title: string;
  description: string;
  seniority: string;
  required_skills: string[];
  interview_focus: string[];
};

export type InterviewSummary = {
  id: string;
  status: InterviewStatus;
  document_id: string | null;
  job_offer_id: string | null;
  max_topics: number;
  topics: string[];
  interview_type: InterviewType;
  difficulty: Difficulty;
  language: Language;
  mode: InterviewMode;
  answer_time_limit: number | null;
  focus_topics: string[];
  template: string | null;
  created_at: string;
  completed_at: string | null;
};

export type Interview = InterviewSummary & { turns: Turn[]; current_question: Turn | null };

export type Report = {
  id: string;
  interview_id: string;
  overall_score: number;
  criteria_scores: Record<Criterion, number>;
  topic_scores: { topic: string; score: number; questions: number }[];
  answered: number;
  follow_ups: number;
  summary: string;
  strengths: string[];
  improvements: string[];
  next_steps: string[];
  delivery: DeliverySummary | null;
  created_at: string;
};

export type DeliverySummary = {
  answers: number;
  wpm: number | null;
  fillers_per_minute: number | null;
  top_fillers: string[];
  long_pauses: number;
  longest_pause: number;
  observations: string[];
};

export type Progress = {
  points: {
    interview_id: string;
    completed_at: string;
    overall_score: number;
    criteria_scores: Record<Criterion, number>;
  }[];
  average: number | null;
  best: number | null;
  trend: number | null;
};

export type SkillLevel = "strong" | "basic" | "partial" | "missing";

export type SkillMatchItem = {
  skill: string;
  importance: "required" | "nice_to_have";
  level: SkillLevel;
  matched_with: string | null;
  evidence: string | null;
};

export type MatchSummary = {
  id: string;
  document_id: string;
  job_offer_id: string;
  document_name: string;
  job_title: string;
  score: number;
  required_covered: number;
  required_total: number;
  stale: boolean;
  updated_at: string;
};

export type SkillMatch = MatchSummary & {
  skills: SkillMatchItem[];
  summary: string;
  recommendations: { skill: string; action: string }[];
  focus_topics: string[];
  language: Language;
};

/** Settings handed from another page to the new interview form. */
export type InterviewPreset = {
  documentId?: string;
  jobOfferId?: string;
  focusTopics?: string[];
  language?: Language;
  difficulty?: Difficulty;
};

export type MasteryLevel = "weak" | "developing" | "strong";

export type SkillProgress = {
  key: string;
  name: string;
  mastery: number;
  level: MasteryLevel;
  answers: number;
  confident: boolean;
  trend: "up" | "down" | "flat" | null;
  history: number[];
  last_practiced: string;
  next_review: string;
  due: boolean;
};

export type LearningProgress = {
  answered: number;
  skills: SkillProgress[];
  criteria: { name: string; mastery: number; level: MasteryLevel }[];
  due: number;
  next_review_at: string | null;
};

export type BankQuestion = {
  id: string;
  text: string;
  category: string;
  difficulty: Difficulty;
  skills: string[];
  roles: string[];
  key_points: string[];
};

export type ReviewPlan = {
  items: { skill: SkillProgress; questions: BankQuestion[] }[];
  focus_topics: string[];
  difficulty: Difficulty;
  next_review_at: string | null;
};
