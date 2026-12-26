output "service_url" {
  description = "Internal URL of the private Cloud Run service (MCP endpoint is <service_url>/mcp)"
  value       = google_cloud_run_v2_service.stock_swarm_mcp.uri
}

output "mcp_endpoint" {
  description = "Full Streamable HTTP MCP endpoint URL"
  value       = "${google_cloud_run_v2_service.stock_swarm_mcp.uri}/mcp"
}

output "healthcheck_url" {
  description = "Health check URL for verification"
  value       = "${google_cloud_run_v2_service.stock_swarm_mcp.uri}/healthz"
}
