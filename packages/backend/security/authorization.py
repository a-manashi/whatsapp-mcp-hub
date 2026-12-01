from enum import Enum


class Role(str, Enum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"


class Permission(str, Enum):
    VIEW_ORGANIZATION = "view_organization"
    UPDATE_ORGANIZATION = "update_organization"
    VIEW_MEMBERS = "view_members"
    MANAGE_MEMBERS = "manage_members"
    ASSIGN_ADMIN = "assign_admin"
    TRANSFER_OWNERSHIP = "transfer_ownership"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.ADMIN: frozenset(
        {
            Permission.VIEW_ORGANIZATION,
            Permission.UPDATE_ORGANIZATION,
            Permission.VIEW_MEMBERS,
            Permission.MANAGE_MEMBERS,
        }
    ),
    Role.MEMBER: frozenset({Permission.VIEW_ORGANIZATION, Permission.VIEW_MEMBERS}),
}


def has_permission(role: str, permission: Permission) -> bool:
    try:
        parsed = Role(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS[parsed]
