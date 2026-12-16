output "application_url" {
  description = "Same-origin frontend and API endpoint exposed by the ALB."
  value       = "http://${aws_lb.this.dns_name}"
}

output "backend_task_definition_arn" {
  description = "Task definition that can be run once to seed the MetaDrive corpus into EFS."
  value       = aws_ecs_task_definition.backend.arn
}

output "cluster_arn" {
  value = aws_ecs_cluster.this.arn
}

output "backend_repository_url" {
  value = aws_ecr_repository.backend.repository_url
}

output "frontend_repository_url" {
  value = aws_ecr_repository.frontend.repository_url
}
