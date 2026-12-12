export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Project {
  id: string;
  owner_id: string;
  title: string;
  description: string;
  domain: string;
  target_deadline: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface Requirement {
  id: string;
  project_id: string;
  code: string;
  title: string;
  description: string;
  priority: string;
  acceptance_criteria: string;
  validation_status: string;
  approval_state: string;
  version: number;
}

export interface Decision {
  id: string;
  project_id: string;
  code: string;
  title: string;
  context: string;
  options_considered: string[];
  chosen_option: string;
  trade_offs: string;
  approval_state: string;
}

export interface Task {
  id: string;
  project_id: string;
  requirement_id: string | null;
  code: string;
  title: string;
  description: string;
  phase: string;
  status: "todo" | "in_progress" | "blocked" | "done";
  estimated_hours: number;
  actual_hours: number;
  priority_weight: number;
  due_date: string | null;
  approval_state: string;
}

export interface Dependency {
  id: string;
  predecessor_task_id: string;
  successor_task_id: string;
  dependency_type: string;
}

export interface Skill {
  id: string;
  name: string;
  category: string;
  current_level: number;
  target_level: number;
  learning_priority: number;
}

export interface TestCase {
  id: string;
  requirement_id: string;
  code: string;
  title: string;
  execution_status: "draft" | "passing" | "failing" | "skipped";
}

export interface Evidence {
  id: string;
  source_type: string;
  title: string;
  source_url: string;
  citation_text: string;
  trust_level: string;
}

export interface ProjectContextSnapshot {
  project_id: string;
  requirements: Requirement[];
  decisions: Decision[];
  tasks: Task[];
  dependencies: Dependency[];
  skills: Skill[];
  artifacts: unknown[];
  test_cases: TestCase[];
  evidence: Evidence[];
}

export interface Proposal {
  id: string;
  project_id: string;
  proposer_type: "user" | "assistant" | "github_sync";
  target_entity_type: string;
  target_entity_id: string | null;
  operation: "create" | "update" | "delete" | "status_change";
  payload_json: Record<string, unknown>;
  rationale: string;
  status: "pending" | "approved" | "rejected" | "superseded";
  review_note: string;
  created_at: string;
  reviewed_at: string | null;
}

export interface AuditEvent {
  id: string;
  project_id: string;
  actor_type: string;
  proposal_id: string | null;
  entity_type: string;
  entity_id: string;
  action: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  created_at: string;
}

export const GUIDANCE_MODULES = [
  { id: 1, name: "Idea & Requirement Analysis", desc: "Idea validation + requirements analysis" },
  { id: 2, name: "Literature Review & Research", desc: "Literature survey + existing work + research gaps" },
  { id: 3, name: "Learning & Skill Gap", desc: "Learning assistant + skill-gap detection + AI tutoring" },
  { id: 4, name: "Technology & System Design", desc: "Technology recommendation + architecture + UML" },
  { id: 5, name: "Project Planning & Timeline", desc: "Project planning + task breakdown + timeline + milestones" },
  { id: 6, name: "Progress & Deadline Manager", desc: "Progress tracking + deadlines + schedule monitoring" },
  { id: 7, name: "Development & Debugging", desc: "Implementation guidance + debugging guidance" },
  { id: 8, name: "Testing & Validation", desc: "Testing strategy + test cases + validation + results analysis" },
  { id: 9, name: "Documentation & Deployment", desc: "Project documentation + deployment guidance" },
  { id: 10, name: "Task Mode — Independent", desc: "Cross-module intelligent task execution" },
] as const;
