resource "random_password" "database" {
  length           = 32
  special          = true
  override_special = "-_"
}

resource "aws_secretsmanager_secret" "database" {
  name_prefix             = "rag-assistant-database-"
  description             = "Static M0 PostgreSQL credentials for the API"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "database" {
  secret_id = aws_secretsmanager_secret.database.id
  secret_string = jsonencode({
    username = "rag"
    password = random_password.database.result
  })
}

resource "aws_db_subnet_group" "database" {
  name       = "rag-assistant-database"
  subnet_ids = [for subnet in aws_subnet.private : subnet.id]
}

resource "aws_db_instance" "database" {
  identifier                  = "rag-assistant-database"
  engine                      = "postgres"
  engine_version              = var.db_engine_version
  instance_class              = var.db_instance_class
  allocated_storage           = 20
  storage_type                = "gp3"
  storage_encrypted           = true
  multi_az                    = false
  db_subnet_group_name        = aws_db_subnet_group.database.name
  vpc_security_group_ids      = [aws_security_group.database.id]
  publicly_accessible         = false
  db_name                     = "rag"
  username                    = "rag"
  password                    = random_password.database.result
  manage_master_user_password = false
  backup_retention_period     = 1
  copy_tags_to_snapshot       = true
  delete_automated_backups    = true
  deletion_protection         = false
  apply_immediately           = true

  # Deliberate for M0, which has no data yet; revisit before storing real data.
  skip_final_snapshot = true

  depends_on = [aws_route_table_association.private]
}
