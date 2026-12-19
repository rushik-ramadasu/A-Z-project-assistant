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
