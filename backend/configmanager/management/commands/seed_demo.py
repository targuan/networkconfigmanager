from django.core.management.base import BaseCommand
from django.utils import timezone

from configmanager.models import (
    ChangeControl,
    Configlet,
    ConfigletRevision,
    Device,
    PlatformChoices,
    Task,
    User,
)
from configmanager.services.change_control_service import (
    create_change_control,
    submit_change_control,
)
from configmanager.services.task_service import assign_configlet_to_device


class Command(BaseCommand):
    help = "Initialise des données de démonstration réalistes (EOS, IOS, IOS XE, configlets, tâches et Change Control)."

    def handle(self, *args, **options):
        # 1. Users with distinct RBAC roles
        admin, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@ncm.local",
                "first_name": "Admin",
                "last_name": "Réseau",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        admin.set_password("admin123")
        admin.save()

        operator, _ = User.objects.get_or_create(
            username="operateur",
            defaults={
                "email": "operateur@ncm.local",
                "first_name": "Camille",
                "last_name": "Laurent",
                "role": User.Role.OPERATOR,
            },
        )
        operator.set_password("operateur123")
        operator.save()

        approver, _ = User.objects.get_or_create(
            username="approbateur",
            defaults={
                "email": "approbateur@ncm.local",
                "first_name": "Thomas",
                "last_name": "Bernard",
                "role": User.Role.APPROVER,
            },
        )
        approver.set_password("approbateur123")
        approver.save()

        if Device.objects.exists():
            self.stdout.write(
                self.style.WARNING("Des équipements existent déjà — seed ignoré pour éviter les doublons.")
            )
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
            description="Configuration de référence BGP/ECMP pour les spines Arista EOS du datacenter PAR-DC1.",
            platform=Configlet.TargetPlatform.EOS,
            content=eos_spine_cfg,
            version=1,
            created_by=operator,
            updated_by=operator,
        )
        ConfigletRevision.objects.create(
            configlet=c_eos_spine, version=1, content=eos_spine_cfg, comment="Baseline initiale", author=operator
        )

        c_eos_leaf = Configlet.objects.create(
            name="EOS-Leaf-DC1-VLANs",
            description="Template VLANs et uplink L3 pour les switches Arista EOS Leaf.",
            platform=Configlet.TargetPlatform.EOS,
            content=eos_leaf_cfg,
            version=1,
            created_by=operator,
            updated_by=operator,
        )
        ConfigletRevision.objects.create(
            configlet=c_eos_leaf, version=1, content=eos_leaf_cfg, comment="Baseline initiale", author=operator
        )

        c_iosxe_core = Configlet.objects.create(
            name="IOSXE-Core-Campus",
            description="Baseline sécurité SSH, NTP, Syslog et VLANs pour cœurs Cisco Catalyst 9500 (IOS XE).",
            platform=Configlet.TargetPlatform.IOSXE,
            content=iosxe_core_cfg,
            version=1,
            created_by=operator,
            updated_by=operator,
        )
        ConfigletRevision.objects.create(
            configlet=c_iosxe_core, version=1, content=iosxe_core_cfg, comment="Baseline initiale", author=operator
        )

        c_ios_access = Configlet.objects.create(
            name="IOS-Access-Edge",
            description="Durcissement standard et VLANs d'accès pour commutateurs Cisco IOS 2960X.",
            platform=Configlet.TargetPlatform.IOS,
            content=ios_access_cfg,
            version=1,
            created_by=operator,
            updated_by=operator,
        )
        ConfigletRevision.objects.create(
            configlet=c_ios_access, version=1, content=ios_access_cfg, comment="Baseline initiale", author=operator
        )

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
            site="Marseille Agence",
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

        # 4. Generate realistic tasks + 1 Change Control awaiting approval
        t_leaf = assign_configlet_to_device(d_leaf, c_eos_leaf, user=operator)
        t_iosxe = assign_configlet_to_device(d_iosxe, c_iosxe_core, user=operator)
        # Keep MRS-ACC task standalone pending so operator can also practice creating a new CC
        assign_configlet_to_device(d_ios, c_ios_access, user=operator)

        cc = create_change_control(
            title="Déploiement baseline Q4 — PAR-DC1 & Lyon",
            description="Application des VLANs de production sur PAR-DC1-LEAF01 (EOS) et durcissement SSH/Syslog sur LYO-CORE-C9500-01 (IOS XE).",
            task_ids=[t_leaf.id, t_iosxe.id],
            user=operator,
        )
        submit_change_control(cc, user=operator)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed terminé : 3 utilisateurs (admin/operateur/approbateur), "
                f"{Configlet.objects.count()} configlets, {Device.objects.count()} équipements, "
                f"{Task.objects.count()} tâches, {ChangeControl.objects.count()} Change Control."
            )
        )
