variable "aws_region" {
  description = "AWS region for deploying the LiveKit voice worker stack."
  type        = string
  default     = "me-central-1"
}

variable "project_name" {
  description = "Lowercase prefix used for AWS resource naming."
  type        = string
  default     = "voice-agent"
}

variable "environment" {
  description = "Deployment environment label (dev, staging, prod)."
  type        = string
  default     = "dev"
}

variable "vpc_cidr" {
  description = "CIDR block for the voice worker VPC."
  type        = string
  default     = "10.2.0.0/16"
}

variable "private_subnet_cidrs" {
  description = "Private subnets across two availability zones for ECS Fargate workers."
  type        = list(string)
  default     = ["10.2.10.0/24", "10.2.20.0/24"]
}

variable "availability_zones" {
  description = "Availability zones matching private_subnet_cidrs."
  type        = list(string)
  default     = ["me-central-1a", "me-central-1b"]
}

variable "container_image" {
  description = "Container image URI for the LiveKit voice worker."
  type        = string
  default     = "ghcr.io/example-org/livekit-voice-agent-starter:0.1.0"
}

variable "livekit_url" {
  description = "LiveKit Cloud or self-hosted WebSocket URL."
  type        = string
  default     = "wss://example-project.livekit.cloud"
}

variable "desired_count" {
  description = "Number of concurrent ECS Fargate voice worker tasks."
  type        = number
  default     = 2
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention period in days."
  type        = number
  default     = 30
}
