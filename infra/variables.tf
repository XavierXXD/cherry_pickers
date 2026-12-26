variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run and Artifact Registry"
  type        = string
  default     = "europe-west9"
}

variable "service_name" {
  description = "Name of the Cloud Run service and Artifact Registry repo"
  type        = string
  default     = "stock-swarm-mcp"
}

variable "image" {
  description = "Container image URI in Artifact Registry"
  type        = string
}

variable "allowed_invokers" {
  description = "List of IAM members allowed to invoke the private Cloud Run service (e.g. user:you@example.com)"
  type        = list(string)
  default     = []
}
