# Install dependencies and create deployment package
resource "null_resource" "lambda_dependencies" {
  triggers = {
    source_dir_hash = sha256(join("", [for f in fileset(var.source_dir, "**") : filesha256("${var.source_dir}/${f}")]))
  }

  provisioner "local-exec" {
    command = <<-EOT
      cd ${var.source_dir}
      if [ -f requirements.txt ]; then
        pip3 install -r requirements.txt -t . --quiet
      fi
    EOT
  }
}

data "archive_file" "lambda_zip" {
  type        = "zip"
  source_dir  = var.source_dir
  output_path = "${path.module}/lambda-${basename(var.source_dir)}.zip"
  excludes    = ["__pycache__", "*.pyc", ".pytest_cache"]

  depends_on = [null_resource.lambda_dependencies]
}

resource "aws_lambda_function" "main" {
  filename         = data.archive_file.lambda_zip.output_path
  function_name    = var.function_name
  role             = var.role_arn
  handler          = var.handler
  runtime          = var.runtime
  timeout          = var.timeout
  memory_size      = var.memory_size
  source_code_hash = data.archive_file.lambda_zip.output_base64sha256

  environment {
    variables = var.environment_variables
  }

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = 7

  tags = var.tags
}
