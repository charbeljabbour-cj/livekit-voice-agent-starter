output "ecs_cluster_name" {
  description = "ECS Fargate cluster hosting LiveKit voice agent workers."
  value       = aws_ecs_cluster.voice.name
}

output "secrets_manager_arn" {
  description = "Secrets Manager ARN storing LiveKit and STT/LLM/TTS credentials."
  value       = aws_secretsmanager_secret.voice_credentials.arn
}

output "cloudwatch_log_group" {
  description = "CloudWatch Log Group receiving PII-redacted worker logs."
  value       = aws_cloudwatch_log_group.worker.name
}
