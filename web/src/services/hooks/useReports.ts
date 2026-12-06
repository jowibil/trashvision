import { useState, useEffect } from 'react';
import api from '../../api/axios';
import * as turf from '@turf/turf';

export interface Detection {
  label: string;
  confidence: number;
  bbox: [number, number, number, number]; // [x1, y1, x2, y2]
}

export interface Report {
  report_id: string;
  waste_type: string;
  photo_url: string;
  description: string;
  status: string;
  latitude: number;
  longitude: number;
  reporter_name: string;
  detections?: Detection[];
  timestamp?: Date;   
}

/**
 * Explicit page size for every reports list request. The backend default was
 * silently capping consumers that omitted `limit` at 10 (oldest verified
 * reports dropped off the map/feed without any error); sending it explicitly
 * keeps the web layer immune to future backend default changes. 200 matches
 * the mobile map layer's explicit request (mobile_map_service.dart).
 */
export const REPORTS_LIST_LIMIT = 200;

export const useReports = (status: string = 'verified') => {
  const [reports, setReports] = useState<Report[]>([]);
  const [reportGeoJSON, setReportGeoJSON] = useState<GeoJSON.FeatureCollection | null>(null);
  const [loading, setLoading] = useState(true);

  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const fetchReports = async () => {
      try {
        setLoading(true);
        setFailed(false);
        const response = await api.get(`/reports/?status=${status}`, {
          params: { limit: REPORTS_LIST_LIMIT },
          signal: controller.signal,
        });
        const data: Report[] = response.data;
        
        setReports(data);

        const features = data.map((report) => 
          turf.point([report.longitude, report.latitude], {
            id: report.report_id,
            type: report.waste_type,
            image: report.photo_url,
            description: report.description,
            reporter: report.reporter_name,
            isUserReport: true
          })
        );

        setReportGeoJSON(turf.featureCollection(features));
      } catch (error) {
        if (!controller.signal.aborted) {
          setFailed(true);
          console.error("Error fetching reports:", error);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };

    fetchReports();
    return () => controller.abort();
  }, [status, retry]);

  return { reports, reportGeoJSON, loading, failed, refresh: () => setRetry((n) => n + 1) };
};