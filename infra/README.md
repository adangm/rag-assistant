# M0 AWS infrastructure

Two independent Terraform roots in `us-east-1`: `bootstrap/` keeps the account
budget and state bucket; `main/` owns the disposable application stack. All
resources that support tags receive `Project=rag-assistant` and `ManagedBy=terraform`.

## Prerequisites

- Terraform >= 1.10, Docker, and an authenticated AWS CLI profile with permissions
  to manage this stack, IAM, Budgets, and the state bucket.
- Control of DNS for a subdomain of `logosfirst.dev`. DNS stays at the existing
  provider; Terraform creates no Route 53 resources.
- Run the following Bash commands from the repository root (Git Bash or WSL on
  Windows). Replace the profile name and example email/domain as appropriate.

```sh
export AWS_PROFILE=rag-assistant
export AWS_DEFAULT_REGION=us-east-1
export AWS_PAGER=""
```

## Bootstrap once

Copy `infra/bootstrap/terraform.tfvars.example` to
`infra/bootstrap/terraform.tfvars` and replace `budget_email` with your address.
The real tfvars file is ignored. The USD 50 monthly budget covers the whole AWS
account, with email alerts above 80% actual spend and 100% forecasted spend.

```sh
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output main_backend_config
```

The state bucket depends on the budget, so the budget is created first. The
bucket uses versioning, SSE-S3, blocked public access, enforced bucket ownership,
and `prevent_destroy`. Keep bootstrap's ignored local state backed up securely;
do not destroy this root with the application.

## First deployment

Copy `infra/main/terraform.tfvars.example` to `infra/main/terraform.tfvars` and set
`api_domain`. The default image tag is `latest`; use the same tag below and in
Terraform. Database credentials are generated and stored in Secrets Manager and
the encrypted Terraform state, never in tfvars or outputs. Restrict state bucket
access to trusted operators, including its historical object versions.

Initialize the main root with the bucket from bootstrap:

```sh
STATE_BUCKET=$(terraform -chdir=infra/bootstrap output -raw state_bucket_name)
terraform -chdir=infra/main init -backend-config="bucket=$STATE_BUCKET"
```

The remaining backend values are in `main/versions.tf`: key
`main/terraform.tfstate`, region `us-east-1`, `use_lockfile=true`, and `encrypt=true`.
No DynamoDB table is needed. Keep both generated `.terraform.lock.hcl` files in
Git; `.terraform/`, state files, and real tfvars stay ignored.

Create only the image repository and certificate first:

```sh
terraform -chdir=infra/main apply -target=aws_ecr_repository.api -target=aws_acm_certificate.api
terraform -chdir=infra/main output acm_validation_records
```

Add every printed validation CNAME at the DNS provider. Preserve the full record
name/value (some providers append the zone automatically), use DNS-only records,
and retain them for certificate renewal. Resource targeting is only for this
initial dependency setup; subsequent deployments use a full apply.

Build and push the Linux/x86 image before starting the service:

```sh
IMAGE_TAG=latest
ECR_URL=$(terraform -chdir=infra/main output -raw ecr_repository_url)
ECR_REGISTRY=${ECR_URL%%/*}
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "$ECR_REGISTRY"
docker build --platform linux/amd64 -t "rag-assistant-api:$IMAGE_TAG" .
docker tag "rag-assistant-api:$IMAGE_TAG" "$ECR_URL:$IMAGE_TAG"
docker push "$ECR_URL:$IMAGE_TAG"
terraform -chdir=infra/main apply -var="image_tag=$IMAGE_TAG"
terraform -chdir=infra/main output api_cname
```

The full apply waits for ACM validation and ECS steady state. Add the printed
`api_domain` CNAME pointing to the ALB hostname, wait for DNS propagation, then:

```sh
curl --fail https://rag-api.logosfirst.dev/healthz
```

Use your actual domain; expect HTTP 200 and `{"status":"ok"}`. HTTP redirects to
HTTPS. The public Fargate task accepts port 8000 only from the ALB; RDS accepts
5432 only from the task security group. Private database subnets have no internet
route, and there is no NAT gateway. Two available AZs are selected automatically
in VPC `10.42.0.0/16`; RDS remains single-AZ.

The app uses `DATABASE_URL=postgresql://` plus libpq's `PG*` variables, with TLS
required and username/password injected from secret JSON keys. Linux Fargate
platform 1.4.0 supports [JSON-key secret injection](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html).
PostgreSQL 17 supports pgvector; enabling the extension belongs to the existing
migration workflow, which this Terraform does not run. `/healthz` only requires a
database connection. Later deployments should use a new image tag and a full
apply; overwriting `latest` alone does not trigger an ECS deployment.

## Teardown and verification

Record the VPC and cluster before destroying the main state:

```sh
PROJECT_VPC_ID=$(terraform -chdir=infra/main output -raw vpc_id)
PROJECT_CLUSTER=$(terraform -chdir=infra/main output -raw ecs_cluster_name)
terraform -chdir=infra/main destroy
```

M0 deliberately deletes database data without a final snapshot, removes automated
backups, force-deletes ECR images, and deletes the database secret without a
recovery window. Revisit this policy before storing real data. Bootstrap stays:
the budget and near-empty versioned state bucket have a small residual storage
cost. Remove the API CNAME manually after teardown.

Run all checks below in the same shell/profile/region. Names are the exact names
assigned by this stack; the VPC filter also finds service-managed ENIs without
inherited project tags. Expect empty lists. `ClusterNotFoundException` for the
deleted ECS cluster is expected; other errors require investigation. AWS deletion
and listing can be asynchronous, so repeat until cleanup has finished.

```sh
aws rds describe-db-instances --query "DBInstances[?DBInstanceIdentifier=='rag-assistant-database'].[DBInstanceIdentifier,DBInstanceStatus]"
aws rds describe-db-snapshots --db-instance-identifier rag-assistant-database --query 'DBSnapshots[].[DBSnapshotIdentifier,SnapshotType,Status]'
aws rds describe-db-instance-automated-backups --query "DBInstanceAutomatedBackups[?DBInstanceIdentifier=='rag-assistant-database'].[DBInstanceIdentifier,Status]"
aws ecs list-services --cluster "$PROJECT_CLUSTER" --query 'serviceArns'
aws ecs list-tasks --cluster "$PROJECT_CLUSTER" --desired-status RUNNING --query 'taskArns'
aws elbv2 describe-load-balancers --query "LoadBalancers[?LoadBalancerName=='rag-assistant-api'].[LoadBalancerName,State.Code]"
aws ecr describe-repositories --query "repositories[?repositoryName=='rag-assistant-api'].repositoryName"
aws secretsmanager list-secrets --include-planned-deletion --filters Key=tag-key,Values=Project Key=tag-value,Values=rag-assistant --query "SecretList[?starts_with(Name, 'rag-assistant-database-')].[Name,DeletedDate]"
aws ec2 describe-network-interfaces --filters "Name=vpc-id,Values=$PROJECT_VPC_ID" --query 'NetworkInterfaces[].[NetworkInterfaceId,Status,Description]'
aws logs describe-log-groups --log-group-name-prefix /ecs/rag-assistant-api --query 'logGroups[].logGroupName'
```

All main-stack resources, including the log group, must disappear. Snapshots or
other resources created manually outside Terraform need separate cleanup. Record
a successful deploy/health check/destroy cycle before the first real deployment;
local validation cannot prove that AWS teardown has completed.

## Monthly cost estimate

Planning estimate for `us-east-1`, 730 hours/month, on-demand Linux/x86, no credits
or free tier. **Replace these estimates with actual AWS billing figures after
deployment.**

| Component | Assumption | Estimated USD/month |
| --- | --- | ---: |
| ALB | $0.0225/hour, plus 0-1 average LCU at $0.008/LCU-hour | 16.43-22.27 |
| RDS db.t4g.micro + 20 GB gp3 | Approx. $0.016/hour + $0.115/GB-month | 13.98 |
| One Fargate task | 0.25 vCPU + 0.5 GB, approx. $0.04048/vCPU-hour + $0.004445/GB-hour | 9.01 |
| Public IPv4 | Two ALB addresses + one task address, $0.005/address-hour | 10.95 |
| **Subtotal** | Before storage/logging/secret/API/transfer extras | **50.37-56.21** |

Rate references: [ALB](https://aws.amazon.com/elasticloadbalancing/pricing/),
[RDS PostgreSQL](https://aws.amazon.com/rds/postgresql/pricing/),
[Fargate](https://aws.amazon.com/fargate/pricing/), and
[public IPv4](https://aws.amazon.com/vpc/pricing/). ECR image storage, CloudWatch
logs, Secrets Manager, S3 state versions/requests, data transfer, surplus RDS CPU
credits, taxes, and temporary extra tasks/IPs during deployments are additional.
The fixed footprint already approaches/exceeds the USD 50 budget; budget alerts
do not stop spending. The estimate assumes two ALB addresses at low traffic;
scaling can increase that count.

## Local checks (no AWS credentials)

```sh
terraform fmt -recursive infra
terraform -chdir=infra/bootstrap init -backend=false
terraform -chdir=infra/bootstrap validate
terraform -chdir=infra/bootstrap test
terraform -chdir=infra/main init -backend=false
terraform -chdir=infra/main validate
terraform -chdir=infra/main test
```

Tests use mocked providers and plan only; they create no AWS resources. After an
offline init, use the normal backend initialization command before deployment.
