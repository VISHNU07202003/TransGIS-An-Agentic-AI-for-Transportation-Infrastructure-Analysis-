import type { ChatRequest, ChatResponse, ChatProviders, GeocodeResult, HealthStatus, PlaceResult } from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export class ApiError extends Error {
  constructor(readonly status: number, detail: string) { super(`API error ${status}: ${detail}`); }
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!response.ok) {
    throw new ApiError(response.status, await response.text());
  }
  return response.json();
}

export const api = {
  searchPlaces: (query: string, lat = 29.6516, lon = -82.3248, signal?: AbortSignal) =>
    request<PlaceResult[]>(`/api/places/search?q=${encodeURIComponent(query)}&lat=${lat}&lon=${lon}`, { signal }),

  reversePlace: (lat: number, lon: number, signal?: AbortSignal) =>
    request<PlaceResult>(`/api/places/reverse?lat=${lat}&lon=${lon}`, { signal }),
  health: () => request<HealthStatus>('/health'),

  chatProviders: () => request<ChatProviders>("/api/chat/providers"),

  chat: (req: ChatRequest, accessToken?: string) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) },
      body: JSON.stringify(req),
    }),

  nearbyIntersections: (lat: number, lon: number, radiusM = 250) =>
    request<GeoJSON.FeatureCollection>(
      `/api/intersections/nearby?lat=${lat}&lon=${lon}&radius_m=${radiusM}`
    ),

  intersectionDetails: (id: number) =>
    request<GeoJSON.Feature>(`/api/intersections/${id}`),

  trafficSites: (intersectionId: number, radiusM = 500) =>
    request<GeoJSON.FeatureCollection>(
      `/api/intersections/${intersectionId}/traffic-sites?radius_m=${radiusM}`
    ),

  geocode: (address: string) =>
    request<GeocodeResult>(`/api/geocode?address=${encodeURIComponent(address)}`),
};
