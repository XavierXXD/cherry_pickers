output "service_url" {
  description = "Internal URL of the private Cloud Run service"
  value       = google_cloud_run_v2_service.stock_swarm_mcp.uri
}
