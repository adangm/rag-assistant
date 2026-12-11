data "aws_availability_zones" "available" {
  state = "available"

  filter {
    name   = "zone-type"
    values = ["availability-zone"]
  }
}

locals {
  subnet_indexes = { a = 0, b = 1 }
}

resource "aws_vpc" "main" {
  cidr_block           = "10.42.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "rag-assistant" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = { Name = "rag-assistant" }
}

resource "aws_subnet" "public" {
  for_each = local.subnet_indexes

  vpc_id                  = aws_vpc.main.id
  availability_zone       = sort(data.aws_availability_zones.available.names)[each.value]
  cidr_block              = cidrsubnet(aws_vpc.main.cidr_block, 8, each.value)
  map_public_ip_on_launch = true

  tags = { Name = "rag-assistant-public-${each.key}" }
}

resource "aws_subnet" "private" {
  for_each = local.subnet_indexes

  vpc_id                  = aws_vpc.main.id
  availability_zone       = sort(data.aws_availability_zones.available.names)[each.value]
  cidr_block              = cidrsubnet(aws_vpc.main.cidr_block, 8, each.value + 10)
  map_public_ip_on_launch = false

  tags = { Name = "rag-assistant-private-${each.key}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = { Name = "rag-assistant-public" }
}

resource "aws_route_table_association" "public" {
  for_each = aws_subnet.public

  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}

# Only the automatic VPC-local route is present; RDS has no internet route.
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id

  tags = { Name = "rag-assistant-private" }
}

resource "aws_route_table_association" "private" {
  for_each = aws_subnet.private

  subnet_id      = each.value.id
  route_table_id = aws_route_table.private.id
}
