variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run and Artifact Registry"
  type        = string
  default     = "europe-west1"
}

variable "service_name" {
  description = "Name of the Cloud Run service"
  type        = string
  default     = "mcp-cherry-pickers"
}

variable "create_artifact_registry" {
  description = "Set to false if using an existing repo such as cloud-run-source-deploy"
  type        = bool
  default     = true
}

variable "artifact_registry_repo" {
  description = "Artifact Registry Docker repository ID when create_artifact_registry is true"
  type        = string
  default     = "stock-swarm-mcp"
}

variable "image" {
  description = "Container image URI in Artifact Registry"
  type        = string
}

variable "ingress" {
  description = "Cloud Run ingress policy. Keep INGRESS_TRAFFIC_INTERNAL_ONLY so the service is not exposed publicly."
  type        = string
  default     = "INGRESS_TRAFFIC_INTERNAL_ONLY"

  validation {
    condition = contains([
      "INGRESS_TRAFFIC_INTERNAL_ONLY",
      "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER",
      "INGRESS_TRAFFIC_ALL",
    ], var.ingress)
    error_message = "ingress must be INGRESS_TRAFFIC_INTERNAL_ONLY, INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER, or INGRESS_TRAFFIC_ALL."
  }
}

variable "allowed_invokers" {
  description = "List of IAM members allowed to invoke the private Cloud Run service (e.g. user:you@example.com or serviceAccount:...)"
  type        = list(string)
  default     = []

  validation {
    condition     = !contains(var.allowed_invokers, "allUsers") && !contains(var.allowed_invokers, "allAuthenticatedUsers")
    error_message = "Public principals (allUsers, allAuthenticatedUsers) are not permitted."
  }
}

variable "allowed_hosts" {
  description = "Optional comma-separated Host header allowlist for FastMCP/MCPServer DNS rebinding protection (e.g. '*.a.run.app,localhost:*')"
  type        = string
  default     = ""
}

variable "max_instance_count" {
  description = "Maximum Cloud Run container instances"
  type        = number
  default     = 2
}

variable "deletion_protection" {
  description = "Protect the Cloud Run service from accidental deletion"
  type        = bool
  default     = true
}
