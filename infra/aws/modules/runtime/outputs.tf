output "file_system_id" {
  value = aws_efs_file_system.runtime.id
}

output "access_point_id" {
  value = aws_efs_access_point.runtime.id
}

output "corpus_bucket_name" {
  value = aws_s3_bucket.corpus.bucket
}
