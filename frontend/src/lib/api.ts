import type { AnalyzeResponse, ProjectType, ReplyResponse, EvidenceItem } from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

async function request<T>(path: string, options: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new Error('The BriefReady API could not be reached. Start the backend on port 8000 and try again.');
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = typeof body.detail === 'string' ? body.detail : message;
    } catch {
      // Keep the generic response message.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export function analyzeRequest(text: string, projectType: ProjectType) {
  return request<AnalyzeResponse>('/api/analyze', {
    method: 'POST',
    body: JSON.stringify({ text, project_type: projectType }),
  });
}

export function applyReply(originalText: string, projectType: Exclude<ProjectType, 'auto'>, items: EvidenceItem[], replyText: string) {
  return request<ReplyResponse>('/api/reply', {
    method: 'POST',
    body: JSON.stringify({ original_text: originalText, project_type: projectType, items, reply_text: replyText }),
  });
}
