from django.core.management.base import BaseCommand
from django.utils import timezone

from configmanager.models import (
    ChangeControl,
    Configlet,
    ConfigletRevision,
    Device,
    PlatformChoices,
    Role,
    Task,
    User,
)
from configmanager.services.change_control_service import (
    create_change_control,
    submit_change_control,
)
from configmanager.services.task_service import assign_configlet_to_device, promote_revision_to_intended


class Command(BaseCommand):
    help = "Initialize realistic demo data (EOS, IOS, IOS XE, configlets, tasks and Change Control)."

    def handle(self, *args, **options):
        # 1. Users with distinct RBAC roles
        admin, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@ncm.local",
                "first_name": "Admin",
                "last_name": "Network",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        admin.set_password("admin123")
        admin.save()
        admin.roles.add(Role.objects.get_or_create(name=Role.Name.ADMIN)[0])

        operator, _ = User.objects.get_or_create(
            username="operator",
            defaults={
                "email": "operator@ncm.local",
                "first_name": "Camille",
                "last_name": "Laurent",
            },
        )
        operator.set_password("operator123")
        operator.save()
        operator.roles.add(Role.objects.get_or_create(name=Role.Name.OPERATOR)[0])

        approver, _ = User.objects.get_or_create(
            username="approver",
            defaults={
                "email": "approver@ncm.local",
                "first_name": "Thomas",
                "last_name": "Bernard",
            },
        )
        approver.set_password("approver123")
        approver.save()
        approver.roles.add(Role.objects.get_or_create(name=Role.Name.APPROVER)[0])

        if Device.objects.exists():
            self.stdout.write(self.style.WARNING("Devices already exist — seed skipped to avoid duplicates."))
            return

        # 2. Configlets
        eos_spine_cfg = """!
hostname PAR-DC1-SPINE01
!
ntp server 10.255.0.10 prefer
ntp server 10.255.0.11
!
spanning-tree mode mstp
!
management api http-commands
   protocol https
   no shutdown
!
ip routing
!
router bgp 65001
   router-id 10.255.1.1
   maximum-paths 4 ecmp 4
   neighbor LEAF-EVPN peer group
   neighbor LEAF-EVPN remote-as 65100
   neighbor LEAF-EVPN send-community extended
!
end"""

        eos_leaf_cfg = """!
hostname PAR-DC1-LEAF01
!
ntp server 10.255.0.10 prefer
ntp server 10.255.0.11
!
vlan 100
   name PROD-WEB
vlan 200
   name PROD-DB
vlan 300
   name MGMT-INFRA
!
management api http-commands
   protocol https
   no shutdown
!
interface Ethernet1
   description UPLINK-PAR-DC1-SPINE01
   no switchport
   ip address 172.16.0.1/31
!
end"""

        iosxe_core_cfg = """!
hostname LYO-CORE-C9500-01
!
service timestamps debug datetime msec localtime
service timestamps log datetime msec localtime
!
ntp server 10.255.0.10 prefer
logging host 10.255.0.50
!
ip domain name corp.internal
ip ssh version 2
!
vlan 10
 name CORP-USERS
vlan 20
 name CORP-VOIP
vlan 99
 name NETWORK-MGMT
!
interface GigabitEthernet1/0/1
 description UPLINK-DC-WAN
 switchport mode trunk
 switchport trunk allowed vlan 10,20,99
!
line vty 0 15
 transport input ssh
!
end"""

        ios_access_cfg = """!
hostname MRS-ACC-2960X-01
!
service timestamps log datetime msec
no ip http server
ip http secure-server
!
ntp server 10.255.0.10
snmp-server community READONLY_CORP RO
!
vlan 10
 name USERS-FLOOR1
vlan 20
 name VOIP-FLOOR1
!
interface GigabitEthernet0/1
 description POSTE-BUREAU
 switchport mode access
 switchport access vlan 10
 spanning-tree portfast
!
line vty 0 4
 transport input ssh
!
end"""

        c_eos_spine = Configlet.objects.create(
            name="EOS-Spine-DC1-Standard",
            description="Reference BGP/ECMP configuration for Arista EOS spines in the PAR-DC1 datacenter.",
            platform=Configlet.TargetPlatform.EOS,
        )
        revision = ConfigletRevision.objects.create(
            configlet=c_eos_spine, version=1, content=eos_spine_cfg, comment="Initial baseline", author=operator
        )
        c_eos_spine.intended_revision = revision
        c_eos_spine.save(update_fields=["intended_revision"])

        c_eos_leaf = Configlet.objects.create(
            name="EOS-Leaf-DC1-VLANs",
            description="VLANs and L3 uplink template for Arista EOS Leaf switches.",
            platform=Configlet.TargetPlatform.EOS,
        )
        revision = ConfigletRevision.objects.create(
            configlet=c_eos_leaf, version=1, content=eos_leaf_cfg, comment="Initial baseline", author=operator
        )
        c_eos_leaf.intended_revision = revision
        c_eos_leaf.save(update_fields=["intended_revision"])

        c_iosxe_core = Configlet.objects.create(
            name="IOSXE-Core-Campus",
            description="SSH, NTP, Syslog and VLANs security baseline for Cisco Catalyst 9500 cores (IOS XE).",
            platform=Configlet.TargetPlatform.IOSXE,
        )
        revision = ConfigletRevision.objects.create(
            configlet=c_iosxe_core, version=1, content=iosxe_core_cfg, comment="Initial baseline", author=operator
        )
        c_iosxe_core.intended_revision = revision
        c_iosxe_core.save(update_fields=["intended_revision"])

        c_ios_access = Configlet.objects.create(
            name="IOS-Access-Edge",
            description="Standard hardening and access VLANs for Cisco IOS 2960X switches.",
            platform=Configlet.TargetPlatform.IOS,
        )
        revision = ConfigletRevision.objects.create(
            configlet=c_ios_access, version=1, content=ios_access_cfg, comment="Initial baseline", author=operator
        )
        c_ios_access.intended_revision = revision
        c_ios_access.save(update_fields=["intended_revision"])

        # 3. Devices (simulated so full workflow works immediately)
        Device.objects.create(
            hostname="PAR-DC1-SPINE01",
            management_ip="10.255.1.1",
            platform=PlatformChoices.EOS,
            model="DCS-7280SR3",
            os_version="4.32.1F",
            site="Paris DC1",
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            configlet=c_eos_spine,
            running_config=eos_spine_cfg,
            intended_config=eos_spine_cfg,
            status=Device.SyncStatus.IN_SYNC,
            last_sync_at=timezone.now(),
        )

        d_leaf = Device.objects.create(
            hostname="PAR-DC1-LEAF01",
            management_ip="10.255.1.11",
            platform=PlatformChoices.EOS,
            model="DCS-7050SX3",
            os_version="4.32.1F",
            site="Paris DC1",
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="""!
hostname PAR-DC1-LEAF01
!
ntp server 10.255.0.10 prefer
!
vlan 100
   name PROD-WEB
!
management api http-commands
   protocol https
   no shutdown
!
end""",
            status=Device.SyncStatus.UNASSIGNED,
            last_sync_at=timezone.now(),
        )

        d_iosxe = Device.objects.create(
            hostname="LYO-CORE-C9500-01",
            management_ip="10.255.2.1",
            platform=PlatformChoices.IOSXE,
            model="C9500-40X",
            os_version="17.12.3a",
            site="Lyon Campus",
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="""!
hostname LYO-CORE-C9500-01
!
service timestamps log datetime msec
!
ntp server 192.0.2.10
!
ip domain name legacy.local
!
vlan 10
 name CORP-USERS
!
line vty 0 15
 transport input telnet ssh
!
end""",
            status=Device.SyncStatus.UNASSIGNED,
            last_sync_at=timezone.now(),
        )

        d_ios = Device.objects.create(
            hostname="MRS-ACC-2960X-01",
            management_ip="10.255.3.15",
            platform=PlatformChoices.IOS,
            model="WS-C2960X-48LPS-L",
            os_version="15.2(7)E",
            site="Marseille Office",
            connection_mode=Device.ConnectionMode.SIMULATED,
            transport=Device.Transport.SIMULATED,
            running_config="""!
hostname MRS-ACC-2960X-01
!
ip http server
!
vlan 10
 name USERS-FLOOR1
!
line vty 0 4
 transport input telnet ssh
!
end""",
            status=Device.SyncStatus.UNASSIGNED,
            last_sync_at=timezone.now(),
        )

        # 4. Assign configlets (linkage only), then promote intended revisions
        # to generate the push tasks + 1 Change Control awaiting approval
        assign_configlet_to_device(d_leaf, c_eos_leaf, user=operator)
        assign_configlet_to_device(d_iosxe, c_iosxe_core, user=operator)
        # Keep MRS-ACC task standalone pending so operator can also practice creating a new CC
        assign_configlet_to_device(d_ios, c_ios_access, user=operator)

        t_leaf = promote_revision_to_intended(c_eos_leaf, c_eos_leaf.intended_revision, user=operator)[0]
        t_iosxe = promote_revision_to_intended(c_iosxe_core, c_iosxe_core.intended_revision, user=operator)[0]
        promote_revision_to_intended(c_ios_access, c_ios_access.intended_revision, user=operator)

        cc = create_change_control(
            title="Q4 baseline deployment — PAR-DC1 & Lyon",
            description="Apply production VLANs on PAR-DC1-LEAF01 (EOS) and SSH/Syslog hardening on LYO-CORE-C9500-01 (IOS XE).",
            task_ids=[t_leaf.id, t_iosxe.id],
            user=operator,
        )
        submit_change_control(cc, user=operator)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: 3 users (admin/operator/approver), "
                f"{Configlet.objects.count()} configlets, {Device.objects.count()} devices, "
                f"{Task.objects.count()} tasks, {ChangeControl.objects.count()} Change Control."
            )
        )
