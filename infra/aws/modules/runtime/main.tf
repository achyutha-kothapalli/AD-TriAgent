resource "aws_efs_file_system" "runtime" {
  encrypted        = true
  performance_mode = "generalPurpose"
  throughput_mode  = "bursting"

  lifecycle_policy {
    transition_to_ia = "AFTER_30_DAYS"
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-runtime" })
}

resource "aws_efs_backup_policy" "runtime" {
  file_system_id = aws_efs_file_system.runtime.id

  backup_policy {
    status = "ENABLED"
  }
}

resource "aws_efs_access_point" "runtime" {
  file_system_id = aws_efs_file_system.runtime.id

  posix_user {
    gid = 1000
    uid = 1000
  }

  root_directory {
    path = "/triagent"

    creation_info {
      owner_gid   = 1000
      owner_uid   = 1000
      permissions = "0755"
    }
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}-runtime" })
}

resource "aws_efs_mount_target" "runtime" {
  count = length(var.subnet_ids)

  file_system_id  = aws_efs_file_system.runtime.id
  subnet_id       = var.subnet_ids[count.index]
  security_groups = [var.runtime_security_group_id]
}

resource "aws_s3_bucket" "corpus" {
  bucket_prefix = "${var.name_prefix}-corpus-"

  tags = merge(var.tags, { Name = "${var.name_prefix}-corpus" })
}

resource "aws_s3_bucket_public_access_block" "corpus" {
  bucket = aws_s3_bucket.corpus.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "corpus" {
  bucket = aws_s3_bucket.corpus.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "corpus" {
  bucket = aws_s3_bucket.corpus.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
