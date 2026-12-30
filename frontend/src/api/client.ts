import type {
  AuditEvent,
  GitHubImportContextResponse,
  GitHubSDLCStatus,
  GuidanceQueryResponse,
  PlanningSummary,
  Project,
  ProjectContextSnapshot,
  Proposal,
  TokenResponse,
  User,
} from "../types/models";

const TOKEN_KEY = "az_assistant_token";

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    if (
      res.status === 401 &&
      token &&
      !path.startsWith("/api/v1/auth/login") &&
      !path.startsWith("/api/v1/auth/register") &&
      !path.startsWith("/api/v1/auth/forgot-password") &&
      !path.startsWith("/api/v1/auth/reset-password")
    ) {
      setStoredToken(null);
      unauthorizedHandler?.();
    }
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: { msg?: string }) => d.msg || JSON.stringify(d)).join("; ");
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  register(email: string, password: string, full_name: string): Promise<TokenResponse> {
    return request<TokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    });
  },
  login(email: string, password: string): Promise<TokenResponse> {
    return request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  me(): Promise<User> {
    return request<User>("/api/v1/auth/me");
  },
  forgotPassword(
    email: string
  ): Promise<{ message: string; delivery_mode: string; dev_otp?: string | null }> {
    return request<{ message: string; delivery_mode: string; dev_otp?: string | null }>(
      "/api/v1/auth/forgot-password",
      {
        method: "POST",
        body: JSON.stringify({ email }),
      }
    );
  },
  resetPassword(
    email: string,
    otp: string,
    new_password: string
  ): Promise<{ message: string }> {
    return request<{ message: string }>("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ email, otp, new_password }),
    });
  },
  listProjects(): Promise<Project[]> {
    return request<Project[]>("/api/v1/projects");
  },
  createProject(data: {
    title: string;
    description: string;
    domain: string;
    target_deadline?: string | null;
  }): Promise<Project> {
    return request<Project>("/api/v1/projects", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },
  updateProject(
    projectId: string,
    data: {
      title?: string;
      description?: string;
      domain?: string;
      target_deadline?: string | null;
      status?: string;
    }
  ): Promise<Project> {
    return request<Project>(`/api/v1/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },
  deleteProject(projectId: string): Promise<void> {
    return request<void>(`/api/v1/projects/${projectId}`, {
      method: "DELETE",
    });
  },
  createProjectFromGitHub(
    repo_url: string,
    github_token?: string,
    auto_import_proposals = true
  ): Promise<Project> {
    return request<Project>("/api/v1/projects/from-github", {
      method: "POST",
      body: JSON.stringify({
        repo_url,
        github_token: github_token || null,
        auto_import_proposals,
      }),
    });
  },
  getGuidanceHistory(projectId: string): Promise<{
    project_id: string;
    total: number;
    items: Array<{
      id: string;
      module_id: number;
      module_name: string;
      provider: string;
      prompt_preview: string;
      latency_ms: number;
      staged_proposal_id: string | null;
      created_at: string;
    }>;
  }> {
    return request(`/api/v1/projects/${projectId}/guidance/history`);
  },
  searchResearchPapers(
    projectId: string,
    q: string,
    sort: "relevance" | "citations" = "relevance"
  ): Promise<{
    query: string;
    source: string;
    results: Array<{
      title: string;
      authors: string[];
      year: number | null;
      venue: string;
      cited_by_count: number;
      source_url: string;
      citation_text: string;
    }>;
  }> {
    return request(
      `/api/v1/projects/${projectId}/research/search?q=${encodeURIComponent(q)}&sort=${sort}`
    );
  },
  savePaperAsEvidence(
    projectId: string,
    paper: { title: string; source_url: string; citation_text: string }
  ): Promise<{ proposal_id: string; status: string; message: string }> {
    return request(`/api/v1/projects/${projectId}/research/save-evidence`, {
      method: "POST",
      body: JSON.stringify(paper),
    });
  },
  getLearningRoadmap(projectId: string): Promise<{
    project_id: string;
    total_gaps: number;
    total_study_hours: number;
    items: Array<{
      skill_id: string;
      name: string;
      category: string;
      current_level: number;
      target_level: number;
      gap: number;
      priority_score: number;
      estimated_study_hours: number;
      recommended_path: string;
      search_query: string;
    }>;
  }> {
    return request(`/api/v1/projects/${projectId}/research/learning-roadmap`);
  },
  createGitHubRepoForProject(
    projectId: string,
    data: {
      repo_name: string;
      description?: string;
      private?: boolean;
      github_token?: string;
    }
  ): Promise<GitHubSDLCStatus> {
    return request<GitHubSDLCStatus>(`/api/v1/projects/${projectId}/github/create-repo`, {
      method: "POST",
      body: JSON.stringify({
        repo_name: data.repo_name,
        description: data.description ?? "",
        private: data.private ?? false,
        github_token: data.github_token || null,
      }),
    });
  },
  listMembers(projectId: string): Promise<{
    project_id: string;
    is_owner: boolean;
    owner: {
      user_id: string;
      email: string;
      full_name: string;
      role: string;
      can_edit: boolean;
      can_approve: boolean;
    };
    members: Array<{
      id: string;
      user_id: string;
      email: string;
      full_name: string;
      role: string;
      can_edit: boolean;
      can_approve: boolean;
      created_at: string;
    }>;
  }> {
    return request(`/api/v1/projects/${projectId}/members`);
  },
  addMember(
    projectId: string,
    data: { email: string; role: "editor" | "viewer"; can_edit: boolean; can_approve: boolean }
  ) {
    return request(`/api/v1/projects/${projectId}/members`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },
  updateMember(
    projectId: string,
    memberId: string,
    data: { role?: "editor" | "viewer"; can_edit?: boolean; can_approve?: boolean }
  ) {
    return request(`/api/v1/projects/${projectId}/members/${memberId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },
  removeMember(projectId: string, memberId: string): Promise<void> {
    return request<void>(`/api/v1/projects/${projectId}/members/${memberId}`, {
      method: "DELETE",
    });
  },
  generateBlueprint(
    projectId: string,
    data: {
      idea: string;
      target_users?: string;
      preferred_stack?: string;
      stage_proposals?: boolean;
    }
  ): Promise<{ blueprint: unknown; staged_counts: Record<string, number> | null }> {
    return request(`/api/v1/projects/${projectId}/blueprint/generate`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },
  applyBlueprint(
    projectId: string,
    blueprint: unknown
  ): Promise<{ staged_counts: Record<string, number>; total_staged: number; message: string }> {
    return request(`/api/v1/projects/${projectId}/blueprint/apply`, {
      method: "POST",
      body: JSON.stringify({ blueprint }),
    });
  },
  getLatestBlueprint(projectId: string): Promise<{
    blueprint: unknown | null;
    idea: string;
    target_users: string;
    preferred_stack: string;
    updated_at: string | null;
    refreshed?: boolean;
  }> {
    return request(`/api/v1/projects/${projectId}/blueprint/latest`);
  },
  stageBlueprintTests(
    projectId: string,
    blueprint?: unknown
  ): Promise<{ staged: number; skipped_missing_req: number; message: string }> {
    return request(`/api/v1/projects/${projectId}/blueprint/stage-tests`, {
      method: "POST",
      body: JSON.stringify(blueprint ? { blueprint } : { blueprint: {} }),
    });
  },
  linkBlueprintDependencies(
    projectId: string
  ): Promise<{ staged: number; message: string }> {
    return request(`/api/v1/projects/${projectId}/blueprint/link-dependencies`, {
      method: "POST",
    });
  },
  getGuidanceMessages(projectId: string): Promise<{
    project_id: string;
    items: Array<{
      id: string;
      role: "user" | "assistant";
      module_id: number;
      module_name: string;
      provider: string;
      content: string;
      code_snippet: string | null;
      created_at: string;
    }>;
  }> {
    return request(`/api/v1/projects/${projectId}/guidance/messages`);
  },
  clearGuidanceMessages(projectId: string): Promise<{ cleared: boolean }> {
    return request(`/api/v1/projects/${projectId}/guidance/messages`, {
      method: "DELETE",
    });
  },
  exportProjectReadme(projectId: string): Promise<{ filename: string; content: string }> {
    return request(`/api/v1/projects/${projectId}/export-readme`);
  },
  renderBlueprintDiagram(
    projectId: string,
    code: string
  ): Promise<{ svg: string; source: string }> {
    return request(`/api/v1/projects/${projectId}/blueprint/render-diagram`, {
      method: "POST",
      body: JSON.stringify({ code }),
    });
  },
  getPlanningSummary(projectId: string): Promise<PlanningSummary> {
    return request<PlanningSummary>(`/api/v1/projects/${projectId}/planning/summary`);
  },
  getContext(projectId: string): Promise<ProjectContextSnapshot> {
    return request<ProjectContextSnapshot>(`/api/v1/projects/${projectId}/context`);
  },
  listProposals(projectId: string): Promise<Proposal[]> {
    return request<Proposal[]>(`/api/v1/projects/${projectId}/proposals`);
  },
  createProposal(
    projectId: string,
    data: {
      proposer_type: "user" | "assistant" | "github_sync";
      target_entity_type: string;
      target_entity_id?: string | null;
      operation: "create" | "update" | "delete" | "status_change";
      payload_json: Record<string, unknown>;
      rationale: string;
    }
  ): Promise<Proposal> {
    return request<Proposal>(`/api/v1/projects/${projectId}/proposals`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },
  approveProposal(projectId: string, proposalId: string, review_note = ""): Promise<Proposal> {
    return request<Proposal>(
      `/api/v1/projects/${projectId}/proposals/${proposalId}/approve`,
      {
        method: "POST",
        body: JSON.stringify({ review_note }),
      }
    );
  },
  rejectProposal(projectId: string, proposalId: string, review_note = ""): Promise<Proposal> {
    return request<Proposal>(
      `/api/v1/projects/${projectId}/proposals/${proposalId}/reject`,
      {
        method: "POST",
        body: JSON.stringify({ review_note }),
      }
    );
  },
  listAuditEvents(projectId: string): Promise<AuditEvent[]> {
    return request<AuditEvent[]>(`/api/v1/projects/${projectId}/audit-events`);
  },
  getGitHubSDLC(projectId: string): Promise<GitHubSDLCStatus> {
    return request<GitHubSDLCStatus>(`/api/v1/projects/${projectId}/github`);
  },
  linkGitHubRepo(
    projectId: string,
    repo_url: string,
    github_token?: string
  ): Promise<GitHubSDLCStatus> {
    return request<GitHubSDLCStatus>(`/api/v1/projects/${projectId}/github/link`, {
      method: "POST",
      body: JSON.stringify({
        repo_url,
        github_token: github_token || null,
      }),
    });
  },
  syncGitHubRepo(projectId: string, github_token?: string): Promise<GitHubSDLCStatus> {
    return request<GitHubSDLCStatus>(`/api/v1/projects/${projectId}/github/sync`, {
      method: "POST",
      body: JSON.stringify({ github_token: github_token || null }),
    });
  },
  unlinkGitHubRepo(projectId: string): Promise<void> {
    return request<void>(`/api/v1/projects/${projectId}/github/link`, {
      method: "DELETE",
    });
  },
  importGitHubContext(
    projectId: string,
    github_token?: string
  ): Promise<GitHubImportContextResponse> {
    return request<GitHubImportContextResponse>(
      `/api/v1/projects/${projectId}/github/import-context`,
      {
        method: "POST",
        body: JSON.stringify({ github_token: github_token || null }),
      }
    );
  },
  queryGuidance(
    projectId: string,
    prompt: string,
    module_id?: number | null,
    propose_changes = true
  ): Promise<GuidanceQueryResponse> {
    return request<GuidanceQueryResponse>(`/api/v1/projects/${projectId}/guidance/query`, {
      method: "POST",
      body: JSON.stringify({ prompt, module_id: module_id ?? null, propose_changes }),
    });
  },
};
