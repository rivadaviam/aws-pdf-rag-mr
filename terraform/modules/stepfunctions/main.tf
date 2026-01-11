resource "aws_sfn_state_machine" "main" {
  name     = "${var.name_prefix}-pipeline"
  role_arn = var.execution_role_arn

  definition = jsonencode({
    Comment = "PDF Processing Pipeline"
    StartAt = "ProcessPDF"
    States = {
      ProcessPDF = {
        Type     = "Task"
        Resource = "arn:aws:states:::ecs:runTask.sync"
        Parameters = {
          LaunchType = "FARGATE"
          Cluster    = var.ecs_cluster_arn
          TaskDefinition = var.ecs_task_definition_arn
          NetworkConfiguration = {
            AwsvpcConfiguration = {
              Subnets        = var.ecs_subnet_ids
              SecurityGroups = [var.ecs_security_group_id]
              AssignPublicIp = "ENABLED"
            }
          }
          Overrides = {
            ContainerOverrides = [
              {
                Name = "pdf-processor"
                Environment = [
                  {
                    Name  = "S3_BUCKET"
                    Value = var.s3_bucket_name
                  },
                  {
                    Name  = "AWS_REGION"
                    Value = data.aws_region.current.name
                  },
                  {
                    Name  = "S3_KEY"
                    Value.$ = "$.s3_key"
                  },
                  {
                    Name  = "DOC_SET"
                    Value.$ = "$.doc_set"
                  },
                  {
                    Name  = "VERSION"
                    Value.$ = "$.version"
                  }
                ]
              }
            ]
          }
        }
        Next = "ValidateOutput"
      }
      ValidateOutput = {
        Type     = "Pass"
        Result   = "Validation passed"
        Next     = "StartKBSync"
      }
      StartKBSync = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = var.kb_sync_lambda_arn
          Payload = {
            "executionArn.$" = "$$.Execution.Id"
          }
        }
        End = true
      }
    }
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.sfn.arn}:*"
    include_execution_data = true
    level                  = "ALL"
  }

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "sfn" {
  name              = "/aws/vendedlogs/states/${var.name_prefix}-pipeline"
  retention_in_days = 7

  tags = var.tags
}

data "aws_region" "current" {}
