terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_project_service" "run" {
  service            = "run.googleapis.com"
  disable_on_destroy = false
}

resource "google_project_service" "artifact_registry" {
  count              = var.create_artifact_registry ? 1 : 0
  service            = "artifactregistry.googleapis.com"
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "repo" {
  count         = var.create_artifact_registry ? 1 : 0
  location      = var.region
  repository_id = var.artifact_registry_repo
  format        = "DOCKER"

  depends_on = [google_project_service.artifact_registry]
}

resource "google_cloud_run_v2_service" "stock_swarm_mcp" {
  name                = var.service_name
  location            = var.region
  deletion_protection = var.deletion_protection

  # Restricts ingress so the service is NOT exposed to the public internet by default.
  ingress = var.ingress

  template {
    scaling {
      min_instance_count = 0
      max_instance_count = var.max_instance_count
    }

    containers {
      image = var.image

      ports {
        container_port = 8080
      }

      env {
        name  = "OUTPUT_DIR"
        value = "/tmp/stock_swarm_output"
      }

      dynamic "env" {
        for_each = var.allowed_hosts != "" ? [var.allowed_hosts] : []
        content {
          name  = "ALLOWED_HOSTS"
          value = env.value
        }
      }

      startup_probe {
        http_get {
          path = "/healthz"
          port = 8080
        }
        initial_delay_seconds = 2
        timeout_seconds       = 3
        period_seconds        = 5
        failure_threshold     = 6
      }

      liveness_probe {
        http_get {
          path = "/healthz"
          port = 8080
        }
        timeout_seconds   = 3
        period_seconds    = 30
        failure_threshold = 3
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
      }
    }
  }

  depends_on = [google_project_service.run]
}

# Grant invocation rights only to specified principals (never allUsers)
resource "google_cloud_run_v2_service_iam_member" "invokers" {
  for_each = toset(var.allowed_invokers)

  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.stock_swarm_mcp.name
  role     = "roles/run.invoker"
  member   = each.value
}
