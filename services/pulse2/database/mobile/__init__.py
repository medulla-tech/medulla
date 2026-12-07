# -*- coding: utf-8; -*-
from sqlalchemy import create_engine, MetaData, select, func, and_, desc, or_, distinct, Table, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.exc import DBAPIError
from sqlalchemy import update, text



from sqlalchemy.ext.automap import automap_base


from datetime import date, datetime, timedelta
from mmc.database.database_helper import DatabaseHelper
from pulse2.database.mobile.schema import Tests, Base
import logging
import json
import time
import requests
import hashlib
from mmc.database.sqlalchemy_session import bind_metadata



logger = logging.getLogger()

# Main class

class MobileDatabase(DatabaseHelper):
    is_activated = False
    session = None
    # Headwind REST API base - configured from config file
    BASE_URL = None
    login = None
    password = None


    def db_check(self):
        self.my_name = "mobile"
        self.configfile = "mobile.ini"
        return DatabaseHelper.db_check(self)

    # Activate DB connection and automap tables
    def activate(self, config):
        """
        Activate the database connection and prepare the metadata and mappers.

        Args:
            config: Configuration object containing database settings.

        Returns:
            bool: True if activation is successful, False otherwise.
        """
        if self.is_activated:
            return None

        self.config = config

        # Load HMDM API configuration from config - fail if not present
        if not hasattr(config, 'hmdm_url') or not hasattr(config, 'hmdm_login') or not hasattr(config, 'hmdm_password'):
            logger.error("HMDM configuration missing in mobile.ini. Please add [hmdm] section with url, login, and password.")
            return False
        
        self.BASE_URL = config.hmdm_url
        self.login = config.hmdm_login
        self.password = config.hmdm_password
        logger.info(f"HMDM API configured: {self.BASE_URL}")

        try:
            # Create a database engine using the provided configuration
            self.db = create_engine(
                self.makeConnectionPath(),
                pool_recycle=self.config.dbpoolrecycle,
                pool_size=self.config.dbpoolsize,
            )
        except Exception as e:
            logger.error(f"Failed to create database engine: {e}")
            return False

        if not self.db_check():
            logger.error("Database check failed.")
            return False

        try:
            # Prepare metadata and automap base for SQLAlchemy
            self.metadata = MetaData()
            bind_metadata(self.metadata, self.db)
            automap = automap_base(metadata=self.metadata)
            automap.prepare(autoload_with=self.db)
            logger.info(f"Tables mappées automatiquement : {list(automap.classes.keys())}")
        except Exception as e:
            logger.error(f"Failed to prepare automap base: {e}")
            return False

        # Lists to exclude or include specific tables for mapping
        exclude_table = []
        include_table = []

        # Dynamically add attributes to the object for each mapped class
        for table_name, mapped_class in automap.classes.items():
            if table_name in exclude_table:
                continue
            setattr(self, table_name.capitalize(), mapped_class)
        # self.Devices = Devices

        if not self.initMappersCatchException():
            self.session = None
            return False

        # Create all tables defined in metadata
        Base.metadata.create_all(bind=self.db)
        self.is_activated = True

        # Execute a sample query to check the database connection
        with self.db.connect() as conn:
            result = conn.execute(text("SELECT * FROM mobile.version LIMIT 1;"))
            re = [element.Number for element in result]
        return True

    def initMappers(self):
        """
        Initialize mappers. This method can be overridden to provide specific mapper initialization.
        """
        return

    def getDbConnection(self):
        NB_DB_CONN_TRY = 2
        ret = None
        for i in range(NB_DB_CONN_TRY):
            try:
                ret = self.db.connect()
            except DBAPIError as e:
                logging.getLogger().error(e)
            except Exception as e:
                logging.getLogger().error(e)
            if ret: break
        if not ret:
            raise Exception(f"Database mobile connection error")
        return ret

    @DatabaseHelper._sessionm
    def tests(self, session):
        ret = session.query(Tests).all()
        lines = []
        for row in ret:
            lines.append(row.toDict())
        return lines
    # Alternate DB-based phone retrieval (we use Headwind REST API instead)
    @DatabaseHelper._sessionm
    # function acces to database retravillé les injections plustard 
    def devices(self, session):
        ret = session.query(
            self.Devices.id,
            self.Devices.serial_number,
            self.Devices.token_update_at,
            self.Devices.created_at,
            self.Devices.updated_at,
            self.Devices.authenticate_at,
            self.Devices.bootstrap_token_at,
            self.Devices.unlock_token_at
        ).all()

        devices_nano = []
        for row in ret:
            device_dict = {
                "id": row.id,
                "serial_number": row.serial_number,
                "token_update_at": row.token_update_at.isoformat() if row.token_update_at else "",
                "created_at": row.created_at.isoformat() if row.created_at else "",
                "updated_at": row.updated_at.isoformat() if row.updated_at else "",
                "authenticate_at": row.authenticate_at.isoformat() if row.authenticate_at else "",
                "bootstrap_token_at": row.bootstrap_token_at.isoformat() if row.bootstrap_token_at else "",
                "unlock_token_at": row.unlock_token_at.isoformat() if row.unlock_token_at else ""
            }

            devices_nano.append(device_dict)

        return devices_nano

    def addHmdmDevice(self, name, configuration_id, description="", groups=None, imei="", phone="", device_id=None, custom1=""):
        """
        Create or update a device in HMDM.
        
        :param name: Device number/name (required)
        :param configuration_id: Configuration ID (required)
        :param description: Device description (optional)
        :param groups: List of group IDs (optional)
        :param imei: Device IMEI (optional)
        :param phone: Device phone number (optional)
        :param device_id: Device ID for updates (optional)
        :return: Response from HMDM or None on error
        """
        # Log all received parameters
        logging.getLogger().info(f"=== addHmdmDevice called ===")
        logging.getLogger().info(f"  name: {repr(name)}")
        logging.getLogger().info(f"  configuration_id: {repr(configuration_id)}")
        logging.getLogger().info(f"  description: {repr(description)}")
        logging.getLogger().info(f"  groups: {repr(groups)}")
        logging.getLogger().info(f"  imei: {repr(imei)}")
        logging.getLogger().info(f"  phone: {repr(phone)}")
        logging.getLogger().info(f"  device_id: {repr(device_id)}")
        
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour créer un appareil.")
            return None

        url = f"{self.BASE_URL}/private/devices"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        device_data = {
            "number": name,
            "configurationId": int(configuration_id)
        }
        logging.getLogger().info(f"Initial device_data: {device_data}")

        if device_id is not None and str(device_id).strip():
            device_data["id"] = int(device_id)
            logging.getLogger().info(f"Added device_id to payload: {device_id}")

        if description:
            device_data["description"] = description
            logging.getLogger().info(f"Added description to payload: {description}")
        
        if groups and isinstance(groups, list):
            device_data["groups"] = [{"id": int(g)} for g in groups if g]
            logging.getLogger().info(f"Added groups to payload: {device_data['groups']}")
        
        if imei:
            device_data["imei"] = imei
            logging.getLogger().info(f"Added imei to payload: {imei}")
        
        if phone:
            device_data["phone"] = phone
            logging.getLogger().info(f"Added phone to payload: {phone}")

        if custom1:
            device_data["custom1"] = custom1
            logging.getLogger().info(f"Added custom1 to payload: {custom1}")

        logging.getLogger().info(f"=== FINAL PAYLOAD ===")
        logging.getLogger().info(f"{json.dumps(device_data, indent=2)}")
        logging.getLogger().info(f"=== END PAYLOAD ===")

        try:
            resp = requests.put(url, json=device_data, headers=headers)
            logging.getLogger().info(f"HMDM device creation HTTP status: {resp.status_code}")
            logging.getLogger().info(f"HMDM device creation response: {resp.text}")
            resp.raise_for_status()
            
            resp_json = resp.json()
            resp_json["message"] = resp_json.get("message") or ""
            resp_json["data"] = resp_json.get("data") or {}
            
            logging.getLogger().info(f"Device '{name}' created successfully in HMDM.")
            return resp_json
        except Exception as e:
            logging.getLogger().error(f"Error creating device '{name}': {e}")
            return None
    
    def updateHmdmDevice(self, device_data):
        """
        Update a device in HMDM.
        
        :param device_data: Dict with device data to update (must include 'id')
        :return: Response from HMDM or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logger.error("Unable to authenticate for device update.")
            return None
        
        device_id = device_data.get('id')
        if not device_id:
            logger.error("Device ID is required for update")
            return None
        
        # current data
        devices = self.getHmdmDevices()
        current_device = None
        for d in devices:
            if str(d.get('id')) == str(device_id):
                current_device = d
                break
        
        if not current_device:
            logger.error(f"Device {device_id} not found")
            return None
        
        # current and updated
        update_payload = {
            "id": int(device_id),
            "number": device_data.get('number', current_device.get('number', '')),
            "configurationId": int(device_data.get('configurationId', current_device.get('configurationId', 1)))
        }
        
        # optional
        description = device_data.get('description', current_device.get('description'))
        if description:
            update_payload['description'] = description
        
        imei = device_data.get('imei', current_device.get('imei'))
        if imei:
            update_payload['imei'] = imei
        
        phone = device_data.get('phone', current_device.get('phone'))
        if phone:
            update_payload['phone'] = phone

        custom1 = device_data.get('custom1', current_device.get('custom1'))
        if custom1:
            update_payload['custom1'] = custom1
        
        if 'groups' in device_data:
            logger.info(f"Groups in device_data: {device_data['groups']}")
            update_payload['groups'] = [{"id": int(g)} for g in device_data['groups'] if g]
        elif current_device.get('groups'):
            logger.info("Using current device groups (groups not in device_data)")
            update_payload['groups'] = current_device.get('groups')
        
        url = f"{self.BASE_URL}/private/devices"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        
        logger.info(f"Updating device with payload: {json.dumps(update_payload, indent=2)}")
        
        try:
            resp = requests.put(url, json=update_payload, headers=headers)
            logger.info(f"Device update HTTP status: {resp.status_code}")
            logger.info(f"Device update response: {resp.text}")
            resp.raise_for_status()
            
            resp_json = resp.json()
            logger.info(f"Device '{update_payload['number']}' updated successfully.")
            return resp_json
        except Exception as e:
            logger.error(f"Error updating device: {e}")
            return None
    
    # HMDM API authentication
    def hash_password(self, password: str)-> str:
        """
        Hasher le mots de passe en md5 
        """
        if password is None:
            return None
        hashed_pwd = hashlib.md5(password.encode()).hexdigest().upper()
        return hashed_pwd

    def get_hmdm_credentials(self, medulla_user: str = None):
        """
        Get HMDM credentials based on Medulla username.
        - If medulla_user is 'root': use config credentials (admin:admin)
        - Otherwise: use medulla_user:admin
        Returns tuple (login, password)
        """
        if medulla_user == 'root' or medulla_user is None:
            return (self.login, self.password)
        else:
            return (medulla_user, 'admin')

    def authenticate(self, login: str = None, password: str = None, medulla_user: str = None) -> str:
        """
        Authentifie l'utilisateur auprès du service MDM en utilisant le mot de passe hashé en MD5.
        Renvoie le hmdmtoken JWT si succès, None sinon.

        If medulla_user is provided, uses dynamic credentials based on Medulla username.
        """
        if medulla_user is not None:
            login, password = self.get_hmdm_credentials(medulla_user)
        elif login is None:
            login = self.login
        if password is None:
            password = self.password
        
        # Check if mobile module is activated and configured
        if not self.is_activated or password is None or login is None:
            logging.getLogger().warning("Mobile module not activated or configured. Skipping authentication.")
            return None

        hashed_pwd = self.hash_password(password)

        url = f"{self.BASE_URL}/public/jwt/login"
        headers = {"Content-Type": "application/json"}
        data = {
            "login": login,
            "password": hashed_pwd
        }

        try:
            resp = requests.post(url, json=data, headers=headers)
            resp.raise_for_status()
            hmtoken = resp.json().get("id_token")

            if not hmtoken:
                raise Exception("Le hmdmtoken JWT est manquant dans la réponse.")

            logging.getLogger().info(f"Authentification réussie pour {login}")
            return hmtoken

        except Exception as e:
            logging.getLogger().error(f"Erreur lors de l'authentification pour {login}: {e}")
            return None
    
    def convert_large_ints(self, obj):
        """
        Recursively convert large integers to strings to avoid XMLRPC serialization errors.
        XMLRPC uses 32-bit signed integers, range: -2147483648 to 2147483647.
        
        :param obj: Object to process (dict, list, or primitive)
        :return: Processed object with large ints converted to strings
        """
        if isinstance(obj, dict):
            return {k: self.convert_large_ints(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self.convert_large_ints(item) for item in obj]
        elif isinstance(obj, int):
            if obj < -2147483648 or obj > 2147483647:
                return str(obj)
        return obj
    
    def getHmdmDevices(self):
        auth = self.authenticate()
        if auth is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer la liste des appareils.")
            return []
        return self.getList(auth)

    def getHmdmDeviceById(self, device_id):
        """Fetch a single device by ID using GET /private/devices/{id}.
        Returns the full device dict (including imei, custom1, etc.) or None."""
        auth = self.authenticate()
        if auth is None:
            logging.getLogger().error("Cannot authenticate to fetch device by ID.")
            return None
        url = f"{self.BASE_URL}/private/devices/{device_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {auth}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            d = data.get("data", data)
            info = d.get("info", {})
            return {
                "id": d.get("id", ""),
                "number": d.get("number", ""),
                "description": d.get("description", ""),
                "statusCode": d.get("statusCode", ""),
                "configurationId": d.get("configurationId", ""),
                "custom1": d.get("custom1", ""),
                "custom2": d.get("custom2", ""),
                "custom3": d.get("custom3", ""),
                "publicIp": d.get("publicIp", ""),
                "imei": d.get("imei", ""),
                "phone": d.get("phone", ""),
                "serial": d.get("serial", ""),
                "launcherVersion": d.get("launcherVersion", ""),
                "mdmMode": d.get("mdmMode", info.get("mdmMode", "")),
                "kioskMode": d.get("kioskMode", info.get("kioskMode", "")),
                "androidVersion": d.get("androidVersion", ""),
                "lastUpdate": d.get("lastUpdate", 0),
                "groups": d.get("groups", []),
            }
        except Exception as e:
            logging.getLogger().error(f"Error fetching device {device_id}: {e}")
            return None

    def getHmdmDevicesOsCount(self):
        """
        Get count of HMDM Android devices for dashboard (all hmdm devices are android)
        Returns: [{'os': 'Android', 'version': 'HMDM', 'count': N}]
        """
        # Check if mobile module is activated before attempting to authenticate
        if not self.is_activated:
            logging.getLogger().info("Mobile module not activated. Skipping HMDM device count.")
            return []
        
        auth = self.authenticate()
        if auth is None:
            logging.getLogger().warning("Authentication to HMDM failed. Skipping device count.")
            return []
        
        url = f"{self.BASE_URL}/private/devices/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {auth}"}
        payload = {"limit": 1, "offset": 0}
        
        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            total_count = data.get("data", {}).get("devices", {}).get("totalItemsCount", 0)
            
            if total_count > 0:
                return [{'os': 'Android', 'version': 'HMDM', 'count': total_count}]
            return []
        except Exception as e:
            logging.getLogger().error(f"Error getting HMDM device count: {e}")
            return []

    def getHmdmOnlineCount(self):
        """
        Get online/offline count of HMDM devices for dashboard.
        online  = statusCode in (green, yellow)
        offline = statusCode in (red, brown, grey)
        """
        if not self.is_activated:
            return {"total": 0, "online": 0, "offline": 0}

        auth = self.authenticate()
        if auth is None:
            return {"total": 0, "online": 0, "offline": 0}

        url = f"{self.BASE_URL}/private/devices/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {auth}"}
        total = 0
        online = 0
        offset = 0
        limit = 100

        try:
            while True:
                payload = {"limit": limit, "offset": offset}
                resp = requests.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                devices = resp.json().get("data", {}).get("devices", {})
                if offset == 0:
                    total = devices.get("totalItemsCount", 0)
                items = devices.get("items", [])
                if not items:
                    break
                for d in items:
                    if d.get("statusCode") in ("green", "yellow"):
                        online += 1
                if len(items) < limit:
                    break
                offset += limit
            return {"total": total, "online": online, "offline": total - online}
        except Exception as e:
            logging.getLogger().error(f"Error getting HMDM online count: {e}")
            return {"total": 0, "online": 0, "offline": 0}

    def getHmdmAllUsers(self):
        """
        Get all HMDM users via GET /private/users/all.
        Returns list of user dicts or empty list on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for getHmdmAllUsers")
            return []
        url = f"{self.BASE_URL}/private/users/all"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            logging.getLogger().info(f"HMDM Users API - Status: {resp.status_code}, URL: {url}")
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"HMDM Users API response type: {type(data)}")
            # Handle both list and dict responses
            if isinstance(data, list):
                return self._sanitize_for_xmlrpc(data)
            elif isinstance(data, dict):
                # Try 'data' key first, then 'users', then return empty
                users = data.get('data', data.get('users', []))
                logging.getLogger().info(f"Extracted {len(users) if isinstance(users, list) else 0} users from dict response")
                return self._sanitize_for_xmlrpc(users) if isinstance(users, list) else []
            return []
        except Exception as e:
            logging.getLogger().error(f"Error fetching HMDM users from {url}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text[:500]}")
            return []

    def getCurrentHmdmUser(self, medulla_user: str = None):
        """
        Get info about the currently authenticated HMDM user.
        Returns dict with user info including role, or None on error.

        @param medulla_user: Medulla username to determine HMDM credentials
        """
        hmtoken = self.authenticate(medulla_user=medulla_user)
        if hmtoken is None:
            logging.getLogger().error("Failed to authenticate when fetching current user.")
            return None

        url = f"{self.BASE_URL}/private/users/current"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

            # Handle dict response with 'data' key
            if isinstance(data, dict) and 'data' in data:
                user_info = data['data']
            elif isinstance(data, dict):
                user_info = data
            else:
                user_info = {}

            logging.getLogger().info(f"Current HMDM user: {user_info.get('login')}, role: {user_info.get('userRole', {}).get('name')}")
            return self._sanitize_for_xmlrpc(user_info)
        except Exception as e:
            logging.getLogger().error(f"Error fetching current HMDM user: {e}")
            return None

    def getHmdmAllRoles(self):
        """
        Get all HMDM roles via GET /private/users/roles.
        Returns list of role dicts or empty list on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for getHmdmAllRoles")
            return []
        url = f"{self.BASE_URL}/private/users/roles"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            logging.getLogger().info(f"HMDM Roles API - Status: {resp.status_code}, URL: {url}")
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"HMDM Roles API response type: {type(data)}, content: {json.dumps(data, indent=2)[:1000]}")
            if isinstance(data, list):
                return data
            return data.get('data', []) if isinstance(data, dict) else []
        except Exception as e:
            logging.getLogger().error(f"Error fetching HMDM roles from {url}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text[:500]}")
            return []

    def getHmdmAllPermissions(self):
        """
        Get all HMDM permissions via GET /private/roles/permissions.
        Returns list of permission dicts or empty list on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for getHmdmAllPermissions")
            return []
        url = f"{self.BASE_URL}/private/roles/permissions"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                return data
            return data.get('data', []) if isinstance(data, dict) else []
        except Exception as e:
            logging.getLogger().error(f"Error fetching HMDM permissions from {url}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text[:500]}")
            return []

    def createOrUpdateHmdmRole(self, name, description=None, permission_ids=None, role_id=None):
        """
        Create or update an HMDM role via PUT /private/roles.
        Returns response dict or None on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for createOrUpdateHmdmRole")
            return None

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        permissions_value = None
        if permission_ids:
            permissions_value = [{"id": int(p)} for p in permission_ids if p]

        url = f"{self.BASE_URL}/private/roles"

        payload = {
            "name": name,
            "description": description or "",
            "permissions": permissions_value or []
        }

        if role_id is not None and role_id != '' and role_id != 0:
            payload["id"] = int(role_id)

        logging.getLogger().info(f"HMDM Role {'Update' if role_id else 'Create'} - URL: {url}")
        logging.getLogger().info(f"HMDM Role Payload: {json.dumps(payload, indent=2)}")

        try:
            resp = requests.put(url, json=payload, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"HMDM Role {'updated' if role_id else 'created'} successfully: {name}")
            return resp.json()
        except Exception as e:
            logging.getLogger().error(f"Error creating/updating HMDM role '{name}': {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text}")
            return None

    def deleteHmdmRole(self, role_id):
        """
        Delete an HMDM role by ID via DELETE /private/roles/{id}.
        Returns True on success, False on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for deleteHmdmRole")
            return False
        url = f"{self.BASE_URL}/private/roles/{int(role_id)}"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"HMDM role {role_id} deleted successfully")
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting HMDM role {role_id}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text}")
            return False


    def createOrUpdateHmdmUser(self, login, role_id, all_devices=True, all_configs=True, user_id=None, device_groups=None, config_ids=None):
        """
        Create or update an HMDM user via PUT /private/users.
        Password is MD5-uppercase of 'admin' (same hash format as authenticate()).
        When all_devices is False, device_groups (list of group IDs) limits visible devices.
        When all_configs is False, config_ids (list of configuration IDs) limits visible configs.
        Returns response dict or None on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for createOrUpdateHmdmUser")
            return None

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        groups_value = None
        if not all_devices and device_groups:
            groups_value = [{"id": int(g)} for g in device_groups if g]

        configs_value = None
        if not all_configs and config_ids:
            configs_value = [{"id": int(c)} for c in config_ids if c]

        url = f"{self.BASE_URL}/private/users"

        if user_id is not None and user_id != '' and user_id != 0:
            # Fetch existing user first
            get_url = f"{self.BASE_URL}/private/users/{int(user_id)}"
            try:
                get_resp = requests.get(get_url, headers=headers)
                get_resp.raise_for_status()
                resp_data = get_resp.json()

                # Extract the data field if response is wrapped
                if 'data' in resp_data:
                    payload = resp_data['data']
                else:
                    payload = resp_data

                logging.getLogger().info(f"Fetched existing user data for update")
            except Exception as e:
                logging.getLogger().error(f"Failed to fetch existing user {user_id}: {e}")
                return None

            # Update only the fields we want to change
            payload["userRole"] = {"id": int(role_id)}
            payload["allDevicesAvailable"] = bool(all_devices)
            payload["allConfigAvailable"] = bool(all_configs)
            payload["groups"] = groups_value
            payload["configurations"] = configs_value
        else:
            # New user - build minimal payload
            payload = {
                "login": login,
                "name": login,
                "email": "",
                "userRole": {"id": int(role_id)},
                "allDevicesAvailable": bool(all_devices),
                "allConfigAvailable": bool(all_configs),
                "groups": groups_value,
                "configurations": configs_value,
            }
            pw_hash = self.hash_password("admin")
            payload["newPassword"] = pw_hash
            payload["confirm"] = "admin"
            payload["confirmModal"] = pw_hash

        logging.getLogger().info(f"HMDM User {'Update' if user_id else 'Create'} - URL: {url}")
        logging.getLogger().info(f"HMDM User Payload: {json.dumps(payload, indent=2)}")

        try:
            resp = requests.put(url, json=payload, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"HMDM User {'updated' if user_id else 'created'} successfully: {login}")
            return resp.json()
        except Exception as e:
            logging.getLogger().error(f"Error creating/updating HMDM user '{login}': {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.getLogger().error(f"Response status: {e.response.status_code}")
                logging.getLogger().error(f"Response body: {e.response.text}")
            return None

    def deleteHmdmUser(self, user_id):
        """
        Delete an HMDM user by ID via DELETE /private/users/other/{id}.
        Returns True on success, False on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Cannot authenticate for deleteHmdmUser")
            return False
        url = f"{self.BASE_URL}/private/users/other/{int(user_id)}"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"HMDM user {user_id} deleted successfully")
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting HMDM user {user_id}: {e}")
            return False

    def getHmdmAuditLogs(self, page_size=50, page_num=1, message_filter="", user_filter=""):
        """
        Fetch audit logs from HMDM and return a normalized list.
        Returns dict with status, data array, and totalItemsCount.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer les logs d'audit.")
            return {"status": "ERROR", "data": [], "totalItemsCount": 0}

        url = f"{self.BASE_URL}/plugins/audit/private/log/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        payload = {
            "pageSize": page_size,
            "pageNum": page_num
        }

        if message_filter:
            payload["messageFilter"] = message_filter
        if user_filter:
            payload["userFilter"] = user_filter

        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()

            raw_data = resp.json()
            if raw_data is None:
                logging.getLogger().error("The audit logs were not retrieved")
                return {"status": "ERROR", "data": [], "totalItemsCount": 0}

            logging.getLogger().info("Audit logs retrieved successfully")

            #  Extract audit items and total count
            data_section = raw_data.get("data", {})
            audit_items = data_section.get("items", [])
            total_items_count = data_section.get("totalItemsCount", 0)

            audit_list = []

            for item in audit_items:
                ts = item.get("createTime")  

                # Convert ms epoch -> formatted date
                if ts:
                    dt = datetime.fromtimestamp(ts / 1000)
                    date_str = dt.strftime("%d/%m/%Y %H:%M:%S.%f")[:-3]
                else:
                    date_str = ""

                action_code = item.get("action", "")
                readable_action = self._convert_action(action_code)
                
                # Get payload details
                payload_data = item.get("payload", "")
                if payload_data and isinstance(payload_data, dict):
                    # Convert dict to formatted string
                    try:
                        payload_str = json.dumps(payload_data, indent=2, ensure_ascii=False)
                    except:
                        payload_str = str(payload_data)
                else:
                    payload_str = str(payload_data) if payload_data else ""

                audit_entry = {
                    "id": item.get("id"),
                    "date": date_str,
                    "login": item.get("login", ""),
                    "ip": item.get("ipAddress", ""),
                    "action": readable_action,
                    "raw_action": action_code,
                    "message": item.get("message", ""),
                    "payload": payload_str
                }

                audit_list.append(audit_entry)

            return {"status": "OK", "data": audit_list, "totalItemsCount": total_items_count}

        except Exception as e:
            logging.getLogger().error(f"Error fetching audit logs: {e}")
            return {"status": "ERROR", "data": [], "totalItemsCount": 0}


    def _convert_action(self, action):
        """
        Convert HMDM audit action code into readable text.
        """
        mapping = {
            "plugin.audit.action.jwt.login": "API client login",
            "plugin.audit.action.user.login": "User login",
            "plugin.audit.action.user.logout": "User logout",
            "plugin.audit.action.update.configuration": "Configuration updated",
            "plugin.audit.action.copy.configuration": "Configuration copied",
            "plugin.audit.action.remove.configuration": "Configuration removed",
            "plugin.audit.action.update.device": "Device updated",
            "plugin.audit.action.remove.device": "Device removed",
            "plugin.audit.action.device.enroll": "Device enrollment",
            "plugin.audit.action.device.unenroll": "Device unenrollment",
            "plugin.audit.action.update.application": "Application updated",
            "plugin.audit.action.update.webapp": "Web application updated",
            "plugin.audit.action.remove.application": "Application removed",
            "plugin.audit.action.update.version": "Application version updated",
            "plugin.audit.action.remove.version": "Application version deleted",
            "plugin.audit.action.update.file": "File updated",
            "plugin.audit.action.remove.file": "File deleted",
            "plugin.audit.action.update.app.config": "Application configurations changed",
            "plugin.audit.action.version.config": "Version configurations changed",
            "plugin.audit.action.update.design": "Design settings updated",
            "plugin.audit.action.update.user.roles": "User role settings updated",
            "plugin.audit.action.update.language": "Language settings updated",
            "plugin.audit.action.update.plugins": "Plugin settings updated",
            "plugin.audit.action.update.user": "User updated",
            "plugin.audit.action.remove.user": "User removed",
            "plugin.audit.action.update.group": "Group updated",
            "plugin.audit.action.remove.group": "Group removed",
            "plugin.audit.action.password.changed": "User password changed",
            "plugin.audit.action.password.reset": "Device password reset",
            "plugin.audit.action.device.reset": "Device factory reset",
            "plugin.audit.action.device.lock": "Device locked"
        }

        return mapping.get(action, action)


    def getHmdmApplications(self):
        """
        Fetch the list of applications from HMDM.
        Returns a list of application dicts adapted for the frontend.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer la liste des applications.")
            return []

        url = f"{self.BASE_URL}/private/applications/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"Applications fetched successfully.")
            return resp.json().get("data")
        except Exception as e:
            logging.getLogger().error(f"Error fetching applications: {e}")
            return None
        
    def getHmdmConfigurationApplications(self, config_id: int):
        """
        Fetch applications linked to a specific configuration.

        :param config_id: Configuration ID
        :return: List of application dicts or [] on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer les applications de la configuration.")
            return []

        url = f"{self.BASE_URL}/private/configurations/applications/{config_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"Applications for configuration {config_id} fetched successfully")
            data = resp.json() or {}
            payload = data.get("data", data)

            if not isinstance(payload, list):
                logging.getLogger().warning(f"Unexpected payload type: {type(payload)}")
                return []
            return payload
        except Exception as e:
            logging.getLogger().error(f"Error fetching applications for configuration {config_id}: {e}")
            return []

    def getHmdmIcons(self):
        """
        Fetch the list of icons from HMDM.
        Returns a list of icon dicts.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Failed to authenticate when fetching icons.")
            return []

        url = f"{self.BASE_URL}/private/icons/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers, json={})
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == "OK":
                logging.getLogger().info(f"Icons fetched successfully.")
                return data.get("data", [])
            else:
                logging.getLogger().error(f"Failed to fetch icons: {data}")
                return []
        except Exception as e:
            logging.getLogger().error(f"Failed to fetch icons: {e}")
            return []

    def addHmdmIcon(self, icon_data: dict):
        """
        Create an icon in HMDM.
        
        :param icon_data: Dict with 'name' (required), 'fileId' (required), and optionally 'fileName'
        :return: Response from HMDM or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Failed to authenticate when creating icon.")
            return None

        url = f"{self.BASE_URL}/private/icons"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        # Build base payload
        payload = {
            "name": icon_data.get("name", ""),
            "fileId": int(icon_data.get("fileId", 0)),
            "fileName": icon_data.get("fileName", "")
        }

        # If an id is provided, treat this as an update operation
        icon_id = icon_data.get("id") if isinstance(icon_data, dict) else None
        is_update = False
        try:
            if icon_id is not None and str(icon_id).strip() != "":
                payload["id"] = int(icon_id)
                is_update = True
        except Exception:
            # ignore invalid id, proceed as create
            is_update = False

        logging.getLogger().info(f"[mobile] addHmdmIcon payload (update={is_update}): {json.dumps(payload)}")

        try:
            # PUT is used for both create and update in HMDM API
            resp = requests.put(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"[mobile] addHmdmIcon response: {json.dumps(data)}")
            if data.get("status") == "OK":
                if is_update:
                    logging.getLogger().info(f"Icon (id={payload.get('id')}) updated successfully.")
                else:
                    logging.getLogger().info(f"Icon created successfully.")
                return data.get("data")
            else:
                action = "update" if is_update else "create"
                logging.getLogger().error(f"Failed to {action} icon: {data}")
                return None
        except Exception as e:
            action = "update" if is_update else "create"
            logging.getLogger().error(f"Failed to {action} icon: {e}")
            return None

    def deleteHmdmIconsById(self, id):
        """
        Delete an icon in HMDM by its ID.
        
        :param id: Icon ID to delete
        :return: True if deletion was successful, False otherwise
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Failed to authenticate when deleting icon.")
            return False

        url = f"{self.BASE_URL}/private/icons/{id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"[mobile] deleteHmdmIconsById response: {json.dumps(data)}")
            if data.get("status") == "OK":
                logging.getLogger().info(f"Icon (id={id}) deleted successfully.")
                return True
            else:
                logging.getLogger().error(f"Failed to delete icon (id={id}): {data}")
                return False
        except Exception as e:
            logging.getLogger().error(f"Failed to delete icon (id={id}): {e}")
            return False

    def searchHmdmDevices(self, filter_text=""):
        """
        Search for devices by name for autocomplete.
        
        :param filter_text: Search filter text
        :return: List of device dicts with id, name
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour la recherche de devices.")
            return []

        url = f"{self.BASE_URL}/private/devices/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        
        payload = {
            "value": filter_text,
            "fastSearch": False,
            "pageSize": 5,
            "pageNum": 1
        }

        try:
            resp = requests.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            try:
                data = resp.json()
            except Exception:
                txt = resp.text.strip()
                return [txt] if txt else []
            logging.getLogger().info(f"Device search completed with filter: {filter_text}")
            devices = data.get("data", {}).get("devices", {}).get("items", [])
            result = [{"id": d["id"], "name": d["number"]} for d in devices]
            return result
        except Exception as e:
            logging.getLogger().error(f"Error searching devices: {e}")
            return []

    def getHmdmDetailedInfo(self, device_number):
        """
        Fetch detailed information for a specific device.
        
        :param device_number: Device number/identifier
        :return: Device information dict or empty dict on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer les infos détaillées.")
            return {}

        url = f"{self.BASE_URL}/plugins/deviceinfo/deviceinfo/private/{device_number}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"Device detailed info fetched successfully for {device_number}.")
            result = data.get("data", {}) if isinstance(data, dict) else data
            
            return self.convert_large_ints(result)
        except Exception as e:
            logging.getLogger().error(f"Error fetching device detailed info: {e}")
            return {}
        
    def getHmdmMessages(self, device_number="", message_filter="", status_filter="",
                    date_from_millis=None, date_to_millis=None,
                    page_size=50, page_num=1):
        """
        Fetch messaging records from HMDM.
        
        :param device_number: Device number filter
        :param message_filter: Message content filter
        :param status_filter: Status filter (all messages, or numeric status 0-4)
        :param date_from_millis: Start date in milliseconds
        :param date_to_millis: End date in milliseconds
        :param page_size: Records per page
        :param page_num: Page number
        :return: List of message records or empty list
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer les messages.")
            return []

        url = f"{self.BASE_URL}/plugins/messaging/private/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        
        payload = {
            "pageSize": page_size,
            "pageNum": page_num,
            "status": -1  # Default to all messages
        }

        STATUS_MAP = {
            0: "Sent",
            1: "Delivered",
            2: "Read",
            3: "Failed",
            4: "Pending",
        }
        
        if device_number:
            payload["deviceFilter"] = device_number
        if message_filter:
            payload["messageFilter"] = message_filter
        if status_filter and status_filter != "all messages":
            try:
                payload["status"] = int(status_filter)
            except (ValueError, TypeError):
                payload["status"] = -1
        if date_from_millis:
            payload["dateFrom"] = date_from_millis
        if date_to_millis:
            payload["dateTo"] = date_to_millis

        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

            messages = data.get("data", {}).get("items", [])
            result = [{"name": m["deviceNumber"], "time": m["ts"]//1000, "message": m["message"], "status": STATUS_MAP.get(m["status"], "Unknown")} for m in messages]

            logging.getLogger().info(f"Messages fetched successfully.")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error fetching messages: {e}")
            return []

    def getHmdmPushMessages(self, device_number="", message_filter="", status_filter="",
                    date_from_millis=None, date_to_millis=None,
                    page_size=50, page_num=1):
        """
        Fetch push messages from HMDM.
        
        :param device_number: Device number filter
        :param message_filter: Message content filter
        :param status_filter: Status filter (all messages, sent, delivered, read)
        :param date_from_millis: Start date in milliseconds
        :param date_to_millis: End date in milliseconds
        :param page_size: Records per page
        :param page_num: Page number
        :return: List of push message records or empty list
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer les messages.")
            return []

        url = f"{self.BASE_URL}/plugins/push/private/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        
        payload = {
            "pageSize": page_size,
            "pageNum": page_num
        }

        STATUS_MAP = {
            0: "Sent",
            1: "Delivered",
            2: "Read",
            3: "Failed",
            4: "Pending",
        }
        
        if device_number:
            payload["deviceNumber"] = device_number
        if message_filter:
            payload["filter"] = message_filter
        if status_filter and status_filter != "all messages":
            payload["status"] = status_filter
        if date_from_millis:
            payload["dateFromMillis"] = date_from_millis
        if date_to_millis:
            payload["dateToMillis"] = date_to_millis

        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"Push messages: {data}")


            messages = data.get("data", {}).get("items", [])
            result = [{"name": m["deviceNumber"], "time": m["ts"]//1000, "type": m["messageType"], "payload": m.get("payload", "")} for m in messages]

            logging.getLogger().info(f"Push messages fetched successfully.")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error fetching push messages: {e}")
            return []

    def getHmdmConfigurations(self):
        """
        Fetch the list of configurations from HMDM.
        Returns a list of configuration dicts with keys: id, name, description.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer la liste des configurations.")
            return []

        url = f"{self.BASE_URL}/private/configurations/list"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            raw = resp.json()
            if raw is None:
                return []

            items = raw if isinstance(raw, list) else raw.get('data') or raw.get('configurations') or []
            configs = []
            for c in items:
                cfg = {
                    'id': c.get('id') or c.get('configurationId'),
                    'name': c.get('name') or c.get('title'),
                    'description': c.get('description') or ''
                }
                configs.append(cfg)
            return configs
        except Exception as e:
            logging.getLogger().error(f"Erreur lors de la récupération des configurations HMDM: {e}")
            return []

    def getHmdmFiles(self):
        """
        Fetch the list of files from HMDM and normalize fields for frontend.
        Returns list of dicts with keys: id, filePath, description, size, uploadTime (seconds), devicePath, external, replaceVariables
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour récupérer la liste des fichiers.")
            return []

        url = f"{self.BASE_URL}/private/web-ui-files/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            raw = resp.json()
            if raw is None:
                return []

            items = raw if isinstance(raw, list) else raw.get('data') or raw.get('files') or []
            files = []
            for f in items:
                # xml overflow
                upload_ms = f.get('uploadTime') or f.get('upload_time') or f.get('upload')
                upload_sec = None
                if isinstance(upload_ms, (int, float)):
                    try:
                        upload_sec = int(upload_ms) // 1000
                    except Exception:
                        upload_sec = None
                raw_size = f.get('size')
                size_mb = None
                if isinstance(raw_size, (int, float)):
                    size_mb = round(raw_size / (1024 * 1024), 1)

                # empty to none
                used_by_apps = f.get('usedByApps')
                if used_by_apps == '':
                    used_by_apps = None
                
                file_entry = {
                    'id': f.get('id'),
                    'filePath': f.get('filePath') or f.get('path') or f.get('url') or '',
                    'url': f.get('url') or '',
                    'description': f.get('description') or '',
                    'size': size_mb,
                    'uploadTime': upload_sec,
                    'devicePath': f.get('devicePath') or f.get('device_path') or '',
                    'external': bool(f.get('external')),
                    'replaceVariables': bool(f.get('replaceVariables')),
                    'usedByConfigurations': self._sanitize_for_xmlrpc(f.get('usedByConfigurations') or []),
                    'usedByApps': self._sanitize_for_xmlrpc(used_by_apps),
                    'usedByIcons': self._sanitize_for_xmlrpc(f.get('usedByIcons') or [])
                }
                files.append(file_entry)
            return files
        except Exception as e:
            logging.getLogger().error(f"Error fetching files: {e}")
            return []

    def uploadFileToHmdm(self, file_path: str, file_name: str, mime_type: str = "application/octet-stream") -> dict:
        """
        Upload an APK/XAPK (or any file) to HMDM via /private/web-ui-files.

        Returns the file metadata (id, url, fileDetails…) sanitized for XML-RPC,
        or None on error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logger.error("Unable to authenticate for file upload.")
            return None

        url = f"{self.BASE_URL}/private/web-ui-files"
        headers = {"Authorization": f"Bearer {hmtoken}"}

        try:
            with open(file_path, "rb") as fh:
                files = {"file": (file_name, fh, mime_type)}
                resp = requests.post(url, headers=headers, files=files)
            logger.info(f"Upload response status: {resp.status_code}")
            logger.info(f"Upload response body: {resp.text}")
            resp.raise_for_status()

            data = resp.json() if resp.text else {}
            if data.get("status") == "OK":
                payload = self._sanitize_for_xmlrpc(data.get("data", {}))
                return payload
            logger.error(f"HMDM returned error during upload: {data.get('message', 'Unknown error')}")
            return None
        except FileNotFoundError:
            logger.error(f"File not found: {file_path}")
            return None
        except Exception as e:
            logger.error(f"Error uploading file to HMDM: {e}", exc_info=True)
            return None
    
    def hmdmRawFile(self, uploaded_file_path, uploaded_file_name, token):
        """
        Upload raw file via multipart to HMDM.
        Returns dict with serverPath, name, raw response or error.
        """
        upload_url = f"{self.BASE_URL}/private/web-ui-files/raw"
        headers = {"Authorization": f"Bearer {token}"}
        resp = None
        try:
            with open(uploaded_file_path, "rb") as fh:
                files = {"file": (uploaded_file_name, fh)}
                resp = requests.post(upload_url, headers=headers, files=files)
                logger.info(f"Raw upload response status: {resp.status_code}")
                logger.info(f"Raw upload response body: {resp.text}")
                resp.raise_for_status()
                upload_resp = resp.json() if resp.text else {}
                upload_data = upload_resp.get("data") or {}
                server_path = upload_data.get("serverPath") or upload_resp.get("serverPath")
                name = upload_data.get("name") or upload_resp.get("name")
                return {"serverPath": server_path, "name": name, "raw": upload_resp}
        except Exception as e:
            logger.error(f"Error in raw upload: {e}", exc_info=True)
            return {"error": True, "message": str(e), "raw_text": resp.text if resp else None}

    def hmdmUploadFile(self, body, token):
        """
        Commit uploaded/external file to HMDM (update endpoint).
        Returns dict with raw response or error.
        Note: Server may return 500 even if file is successfully uploaded.
        """
        update_url = f"{self.BASE_URL}/private/web-ui-files/update"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        resp = None
        try:
            logger.info(f"Sending update request to {update_url}")
            logger.info(f"Headers: {dict((k, v[:20] + '...' if k == 'Authorization' else v) for k, v in headers.items())}")
            logger.info(f"Body: {json.dumps(body)}")
            resp = requests.post(update_url, headers=headers, json=body)
            logger.info(f"Update response status: {resp.status_code}")
            logger.info(f"Update response body: {resp.text}")
            if resp.status_code == 500:
                logger.warning(f"Update endpoint returned 500, attempting to find uploaded file...")
                try:
                    files_url = f"{self.BASE_URL}/private/web-ui-files/search"
                    files_resp = requests.get(files_url, headers=headers)
                    files_resp.raise_for_status()
                    files_data = files_resp.json()
                    files_list = files_data if isinstance(files_data, list) else files_data.get('data', [])
                    
                    target_path = body.get("filePath")
                    for file_item in files_list:
                        if file_item.get("filePath") == target_path:
                            logger.info(f"Found uploaded file after 500: {file_item.get('id')}")
                            return {"raw": file_item}
                    
                    logger.warning(f"Could not find file {target_path} after 500, returning basic response")
                    return {"raw": {"filePath": body.get("filePath"), "tmpPath": body.get("tmpPath")}}
                except Exception as search_err:
                    logger.error(f"Error searching for file after 500: {search_err}")
                    return {"raw": {"filePath": body.get("filePath"), "tmpPath": body.get("tmpPath")}}
            resp.raise_for_status()
            json_resp = resp.json() if resp.text else {}
            if json_resp.get("status") == "ERROR":
                error_msg = json_resp.get("message", "Unknown error")
                logger.warning(f"HMDM returned error: {error_msg}")
                return {"error": True, "message": error_msg, "raw": json_resp}
            return {"raw": json_resp}
        except Exception as e:
            logger.error(f"Error in update/commit: {e}", exc_info=True)
            return {"error": True, "message": str(e), "raw_text": resp.text if resp else None}

    def updateHmdmFile(self, file_data):
        """
        Update a file in HMDM.
        
        :param file_data: Dict with file data to update (must include 'id')
        :return: Dict with status and result
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logger.error("Impossible d'authentifier pour mettre à jour le fichier.")
            return {"status": "ERROR", "message": "auth_failed"}
        
        file_id = file_data.get('id')
        if not file_id:
            logger.error("File ID is required for update")
            return {"status": "ERROR", "message": "missing_file_id"}
        
        # Get current file data to merge with updates
        files = self.getHmdmFiles()
        current_file = None
        for f in files:
            if str(f.get('id')) == str(file_id):
                current_file = f
                break
        
        if not current_file:
            logger.error(f"File {file_id} not found")
            return {"status": "ERROR", "message": "file_not_found"}
        
        upload_time_ms = current_file.get('uploadTime')
        if upload_time_ms:
            if upload_time_ms < 10000000000:  # If it's in seconds
                upload_time_ms = upload_time_ms * 1000
        else:
            import time
            upload_time_ms = int(time.time() * 1000)
        
        size_mb = current_file.get('size')
        size_bytes = int(size_mb * 1024 * 1024) if size_mb else 0
        
        description = file_data.get('description', current_file.get('description'))
        if description == '':
            description = None
            
        devicePath = file_data.get('devicePath', current_file.get('devicePath'))
        if devicePath == '':
            devicePath = None
        
        is_external = file_data.get('external', current_file.get('external', False))
        new_file_path = file_data.get('filePath', current_file.get('filePath', ''))
        
        if is_external:
            external_url = new_file_path if new_file_path else current_file.get('externalUrl', '')
            file_path = None
            url = None
            copyLinkTooltip = f"Copy link: {external_url}" if external_url else ""
        else:
            external_url = None
            file_path = new_file_path
            url = current_file.get('url', '')
            copyLinkTooltip = f"Copy link: {url}" if url else ""
        
        body = {
            "id": int(file_id),
            "filePath": file_path,
            "description": description,
            "url": url,
            "size": size_bytes,
            "uploadTime": upload_time_ms if not is_external else 0,
            "devicePath": devicePath,
            "external": is_external,
            "replaceVariables": file_data.get('replaceVariables', current_file.get('replaceVariables', False)),
            "usedByApps": current_file.get('usedByApps'),
            "usedByIcons": current_file.get('usedByIcons', []),
            "usedByConfigurations": current_file.get('usedByConfigurations', []),
            "removeButtonTooltip": current_file.get('removeButtonTooltip', ''),
            "copyLinkTooltip": copyLinkTooltip
        }
        
        if is_external and external_url:
            body["externalUrl"] = external_url
        
        logger.info(f"UPDATING FILE WITH BODY: {json.dumps(body, indent=2)}")
        logger.info(f"Current file data: {json.dumps(current_file, indent=2)}")
        logger.info(f"Incoming update data: {json.dumps(file_data, indent=2)}")
        
        result = self.hmdmUploadFile(body, hmtoken)
        if result.get("error"):
            return {"status": "ERROR", "message": result.get("message", "Unknown error")}
        
        sanitized_data = self._sanitize_for_xmlrpc(result.get("raw", {}))
        return {"status": "OK", "data": sanitized_data}

    def hmdmFileConfiguration(self, file_id, config_ids, token):
        """
        Link file to configurations in HMDM.
        Returns dict with raw response or error.
        """
        resp_cfg = None
        try:
            if not file_id:
                return {"error": True, "message": "file_id missing"}
            config_url = f"{self.BASE_URL}/private/web-ui-files/configurations"
            configs_payload = []
            for cid in (config_ids if isinstance(config_ids, list) else [config_ids]):
                configs_payload.append({"configurationId": int(cid), "upload": True})
            cfg_body = {"fileId": int(file_id), "configurations": configs_payload}
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            logger.info(f"Linking file {file_id} to configurations: {json.dumps(cfg_body)}")
            resp_cfg = requests.post(config_url, headers=headers, json=cfg_body)
            logger.info(f"Configurations response status: {resp_cfg.status_code}")
            logger.info(f"Configurations response body: {resp_cfg.text}")
            resp_cfg.raise_for_status()
            return {"raw": resp_cfg.json() if resp_cfg.text else {}}
        except Exception as e:
            logger.error(f"Failed to link configurations: {e}", exc_info=True)
            return {"error": True, "message": str(e), "raw_text": resp_cfg.text if resp_cfg else None}

    def addHmdmFile(self, uploaded_file_path=None, uploaded_file_name=None, external_url=None, file_name=None, path_on_device=None, description=None, variable_content=None, configuration_ids=None):
        """
        Add a file to HMDM.

        All arguments are optional:
        - uploaded_file_path: local file path to upload
        - uploaded_file_name: original name of the uploaded file
        - external_url: URL of an external file
        - file_name: name to give the file in HMDM
        - path_on_device: path where the file should be placed on the device
        - description: optional description of the file
        - variable_content: whether the file content should replace variables
        - configuration_ids: list of configuration IDs to link this file to (optional)

        Returns the added file info dict with keys: id, filePath, description, size, uploadTime (seconds),
        devicePath, external, replaceVariables
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logger.error("Impossible d'authentifier pour ajouter le fichier.")
            return {"error": True, "message": "Authentication failed"}

        # work flow: raw upload (if file), then commit, then optional configuration linking
        raw_commit = None
        if uploaded_file_path and uploaded_file_name:
            logger.info(f"Starting file upload: {uploaded_file_name}")
            raw = self.hmdmRawFile(uploaded_file_path, uploaded_file_name, hmtoken)
            if raw.get("error"):
                return {"error": True, "message": f"Raw upload failed: {raw.get('message')}", "raw_text": raw.get("raw_text")}
            tmp_path = raw.get("serverPath")
            chosen_file_path = file_name or raw.get("name") or uploaded_file_name
            body = {
                "tmpPath": tmp_path,
                "filePath": chosen_file_path,
            }
            if path_on_device:
                body["devicePath"] = path_on_device
            if description:
                body["description"] = description
            if variable_content:
                body["replaceVariables"] = True
            logger.info(f"Committing file with body: {json.dumps(body, indent=2)}")
            commit = self.hmdmUploadFile(body, hmtoken)
            if commit.get("error"):
                error_msg = commit.get('message', 'Unknown error')
                logger.error(f"Commit failed: {error_msg}")
                return {"status": "ERROR", "message": error_msg}
            raw_commit = commit.get("raw")

        elif external_url:
            logger.info(f"Adding external file from URL: {external_url}")
            chosen_file_path = file_name or (external_url.split('/')[-1] if external_url else None)
            # external url
            body = {
                "externalUrl": external_url,
                "filePath": chosen_file_path,
                "external": True,
            }
            if path_on_device:
                body["devicePath"] = path_on_device
            if description:
                body["description"] = description
            if variable_content:
                body["replaceVariables"] = True
            logger.info(f"External file body: {json.dumps(body, indent=2)}")
            commit = self.hmdmUploadFile(body, hmtoken)
            if commit.get("error"):
                error_msg = commit.get('message', 'Unknown error')
                logger.error(f"External commit failed: {error_msg}")
                return {"status": "ERROR", "message": error_msg}
            raw_commit = commit.get("raw")

        else:
            return {"error": True, "message": "Either a file or external URL must be provided"}

        if not raw_commit:
            return {"error": True, "message": "Empty response from server after commit"}

        f = raw_commit if isinstance(raw_commit, dict) else (raw_commit[0] if isinstance(raw_commit, list) and len(raw_commit) > 0 else {})
        upload_ms = f.get("uploadTime") or f.get("upload_time") or f.get("upload")
        upload_sec = None
        if isinstance(upload_ms, (int, float)):
            try:
                upload_sec = int(upload_ms) // 1000
            except Exception:
                upload_sec = None
        raw_size = f.get("size") or f.get("fileDetails", {}).get("size")
        size_mb = None
        if isinstance(raw_size, (int, float)):
            size_mb = round(raw_size / (1024 * 1024), 1)

        # Link configurations if requested
        try:
            file_id = f.get('id') or f.get('fileId') or (f.get('data', {}).get('id') if isinstance(f, dict) else None)
            if file_id and configuration_ids:
                cfg_res = self.hmdmFileConfiguration(file_id, configuration_ids, hmtoken)
                if cfg_res.get("error"):
                    logger.error(f"Configuration linking failed: {cfg_res}")
        except Exception as e:
            logger.error(f"Error while attempting to link configurations: {e}", exc_info=True)

        return {
            "id": f.get("id"),
            "filePath": f.get("filePath") or f.get("path") or f.get("url") or f.get("serverPath") or "",
            "description": f.get("description") or "",
            "size": size_mb,
            "uploadTime": upload_sec,
            "devicePath": f.get("devicePath") or f.get("device_path") or "",
            "external": bool(f.get("external")),
            "replaceVariables": bool(f.get("replaceVariables")),
        }

    def deleteFileById(self, file_data: dict = None, file_id: int = None, filePath: str = None):
        """
        Delete a file in HMDM. Can accept full file data dict or just id/filePath.
        Returns dict with status and message.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour supprimer le fichier.")
            return {"status": "ERROR", "message": "auth_failed"}

        url = f"{self.BASE_URL}/private/web-ui-files/remove"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}",
            "Accept": "application/json"
        }

        if file_data:
            body = dict(file_data)  # full copy
            if body.get('usedByApps') == '':
                body['usedByApps'] = None
        else:
            body = {}
            if file_id is not None:
                body['id'] = file_id
            if filePath is not None:
                body['filePath'] = filePath
            if not body:
                logging.getLogger().error("No file data, id or filePath provided for deletion.")
                return {"status": "ERROR", "message": "missing_params"}

        try:
            logging.getLogger().info(f"Deleting file with payload: {json.dumps(body, indent=2)}")
            resp = requests.post(url, headers=headers, json=body)
            logging.getLogger().info(f"Delete response status: {resp.status_code}")
            logging.getLogger().info(f"Delete response body: {resp.text}")
            
            resp.raise_for_status()
            json_resp = resp.json() if resp.text else {}
            
            if json_resp.get("status") == "OK":
                logging.getLogger().info("File deleted successfully")
                return {"status": "OK", "message": ""}
            else:
                error_msg = json_resp.get("message", "Unknown error")
                logging.getLogger().error(f"HMDM returned error: {error_msg}")
                return {"status": "ERROR", "message": error_msg}
        except Exception as e:
            logging.getLogger().error(f"Error deleting file: {e}")
            return {"status": "ERROR", "message": str(e)}

    def assignFileToConfigurations(self, file_id, configuration_ids):
        """
        Assign a file to configurations in HMDM.
        
        :param file_id: File ID
        :param configuration_ids: List of configuration IDs to assign (all others will be unassigned)
        :return: Dict with status and message
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour assigner les configurations.")
            return {"status": "ERROR", "message": "auth_failed"}
        
        # Get all configurations to build the full payload
        all_configs = self.getHmdmConfigurations()
        if not all_configs:
            logging.getLogger().error("Could not fetch configurations list")
            return {"status": "ERROR", "message": "failed_to_fetch_configs"}
        
        config_url = f"{self.BASE_URL}/private/web-ui-files/configurations"
        headers = {
            "Authorization": f"Bearer {hmtoken}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        # Fetch existing assignment records using the correct path-param endpoint.
        # Returns one entry per config; id=null means not assigned, id=N means assigned (record ID needed for unassign).
        existing_assignments = {}  # configurationId (int) -> assignment record id
        all_config_records = []
        try:
            detail_resp = requests.get(f"{config_url}/{file_id}", headers=headers)
            logging.getLogger().info(f"File configs status: {detail_resp.status_code}, body: {detail_resp.text[:500]}")
            if detail_resp.status_code == 200:
                data = detail_resp.json().get('data') or []
                # Use the response records directly as the base payload
                seen = set()
                for rec in data:
                    cfg_id = rec.get('configurationId')
                    rec_id = rec.get('id')
                    if cfg_id is None:
                        continue
                    int_cfg_id = int(cfg_id)
                    # HMDM may return duplicate entries per config; keep first non-null id
                    if int_cfg_id in seen:
                        continue
                    if rec_id is not None:
                        existing_assignments[int_cfg_id] = rec_id
                    all_config_records.append(rec)
                    seen.add(int_cfg_id)
            logging.getLogger().info(f"Existing assignments for file {file_id}: {existing_assignments}")
        except Exception as e:
            logging.getLogger().warning(f"Could not fetch existing assignments (will use id=null): {e}")

        selected_ids = set(int(cid) for cid in (configuration_ids if configuration_ids else []))
        configurations_payload = []

        if all_config_records:
            # Use records from GET /configurations/{file_id} — already correct structure with real IDs
            for rec in all_config_records:
                cfg_id = rec.get('configurationId')
                if cfg_id is None:
                    continue
                int_cfg_id = int(cfg_id)
                is_selected = int_cfg_id in selected_ids
                rec_id = rec.get('id')  # real assignment record id (or null if never assigned)
                entry = dict(rec)  # copy the record as-is
                entry['upload'] = is_selected
                entry['notify'] = rec_id is not None  # notify only when updating an existing assignment
                configurations_payload.append(entry)
        else:
            # Fallback: build from all_configs list (no existing IDs available)
            for cfg in all_configs:
                cfg_id = cfg.get('id')
                if cfg_id is None:
                    continue
                int_cfg_id = int(cfg_id)
                is_selected = int_cfg_id in selected_ids
                existing_id = existing_assignments.get(int_cfg_id)
                configurations_payload.append({
                    "id": existing_id,
                    "customerId": 1,
                    "configurationId": int_cfg_id,
                    "configurationName": cfg.get('name', ''),
                    "fileId": int(file_id),
                    "fileName": None,
                    "upload": is_selected,
                    "remove": False,
                    "notify": existing_id is not None,
                    "common": False
                })
        
        body = {
            "fileId": int(file_id),
            "configurations": configurations_payload
        }
        
        try:
            logging.getLogger().info(f"Assigning file {file_id} to configurations: {json.dumps(body, indent=2)}")
            resp = requests.post(config_url, headers=headers, json=body)
            logging.getLogger().info(f"Response status: {resp.status_code}")
            logging.getLogger().info(f"Response body: {resp.text}")
            
            resp.raise_for_status()
            json_resp = resp.json() if resp.text else {}
            
            if json_resp.get("status") == "OK" or resp.status_code == 200:
                logging.getLogger().info("Configurations assigned successfully")
                return {"status": "OK", "message": ""}
            else:
                error_msg = json_resp.get("message", "Unknown error")
                logging.getLogger().error(f"HMDM returned error: {error_msg}")
                return {"status": "ERROR", "message": error_msg}
        except Exception as e:
            logging.getLogger().error(f"Error assigning configurations: {e}")
            return {"status": "ERROR", "message": str(e)}

    def deleteConfigurationById(self, config_id: int):
        """
        Delete a configuration in HMDM by its ID.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour supprimer la configuration.")
            return False

        url = f"{self.BASE_URL}/private/configurations/{config_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"Configuration {config_id} deleted successfully.")
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting configuration {config_id}: {e}")
            return False

    def getList(self,hmtoken: str):
        url = f"{self.BASE_URL}/private/devices/search"
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        payload = {
            "limit": 100,
            "offset": 0
        }

        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"Liste of device is Ok: {resp.status_code}")

            raw_data = resp.json()
            
            if raw_data is None:
                logging.getLogger().error("La liste n'a pas été récupérée.")
                return None
            
            devices_items = raw_data.get("data", {}).get("devices", {}).get("items", [])

            deviceList = []
            for d in devices_items:
                info = d.get("info", {})
                
                lastUpdate = d.get("lastUpdate", 0)
                lastUpdateSeconds = int(lastUpdate / 1000) if lastUpdate else 0
                
                applications = info.get("applications", [])
                files = info.get("files", [])
                
                device_data = {
                    "id": d.get("id", ""),
                    "number": d.get("number", ""),
                    "description": d.get("description", ""),
                    "statusCode": d.get("statusCode", ""),
                    "configurationId": d.get("configurationId", ""),
                    "custom1": d.get("custom1", ""),
                    "custom2": d.get("custom2", ""),
                    "custom3": d.get("custom3", ""),
                    "publicIp": d.get("publicIp", ""),
                    "imei": d.get("imei", ""),
                    "phone": d.get("phone", ""),
                    "serial": d.get("serial", ""),
                    "launcherVersion": d.get("launcherVersion", ""),
                    "mdmMode": d.get("mdmMode", info.get("mdmMode", "")),
                    "kioskMode": d.get("kioskMode", info.get("kioskMode", "")),
                    "androidVersion": d.get("androidVersion", ""),
                    "lastUpdate": lastUpdateSeconds,
                    "groups": d.get("groups", []),
                    "info": {
                        "permissions": info.get("permissions", []),
                        "defaultLauncher": info.get("defaultLauncher", False),
                        "mdmMode": info.get("mdmMode", False),
                        "kioskMode": info.get("kioskMode", False),
                        "batteryLevel": info.get("batteryLevel", 0),
                        "applicationsCount": len(applications),
                        "filesCount": len(files),
                        "hasFiles": len(files) > 0
                    }
                }
                deviceList.append(device_data)
            logging.getLogger().info(f"device data {deviceList}")

            return deviceList

        except Exception as e:
            logging.getLogger().error(f"une erreur s'est produite {e}")
            return []
            
    def givenNameDesc(self, name, desc):

        device_data = {
        # "id": 0,
        "number": name,
        "description": desc,
        "configurationId": 1  
        }
        
        form = self.createDevice(device_data)
        logging.getLogger().info(f"createDevice response: {form}")
        return form

    # Creating device on hmdm from ower front app
    def createDevice(self, device_data: dict):
        """ Create or update device using put requests in headwind mdmd"""
        
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour créer ou mettre à jour un appareil.")
            return None
        url =  f"{self.BASE_URL}/private/devices"
        

        headers = {"Content-Type": "application/json", "Authorization":f"Bearer {hmtoken}"}

        try:
            logging.getLogger().info(f"Payload sent to Headwind: {json.dumps(device_data, indent=2)}")
            resp = requests.put(url, json=device_data, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"The device has been created successfully")
            resp = resp.json()
            resp["message"] = resp.get("message") or ""
            resp["data"] = resp.get("data") or {}
            return resp
        except Exception as e:
            logging.getLogger().error(f"There is an error: device was not created: {e} ")

    def _strip_file_last_update(self, config_data: dict):
        """Convert millisecond timestamps to seconds to avoid XML-RPC overflow."""
        if not isinstance(config_data, dict):
            return
        timestamp_fields = ['lastUpdate', 'uploadTime', 'createTime']
        # xmlrpc compatibility
        for section in ['files', 'applications', 'applicationSettings']:
            for item in config_data.get(section, []):
                if isinstance(item, dict):
                    for field in timestamp_fields:
                        if field in item and isinstance(item[field], (int, float)):
                            item[field] = int(item[field] / 1000) if item[field] else 0

    def _restore_timestamps_to_milliseconds(self, config_data: dict):
        """Convert timestamps from seconds back to milliseconds for HMDM API."""
        if not isinstance(config_data, dict):
            return
        timestamp_fields = ['lastUpdate', 'uploadTime', 'createTime']
        # xmlrpc compatibility
        for section in ['files', 'applications', 'applicationSettings']:
            for item in config_data.get(section, []):
                if isinstance(item, dict):
                    for field in timestamp_fields:
                        if field in item and isinstance(item[field], (int, float)):
                            item[field] = int(item[field] * 1000) if item[field] else 0

    def getHmdmConfigurationById(self, config_id: int, base_url: str = None):
        """
        Fetch full configuration data for a given configuration ID (requires auth).

        :param config_id: Configuration ID
        :param base_url: Optional base URL if HMDM is hosted elsewhere
        :return: Configuration JSON or None
        """

        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error(
                "Impossible d'authentifier pour récupérer la configuration."
            )
            return None

        url = f"{self.BASE_URL}/private/configurations/{config_id}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            raw = resp.json()
            config_data = raw.get('data', {})

            # Remove fields with large integers that exceed XML-RPC limits
            self._strip_file_last_update(config_data)
            
            # Log the configuration for debugging
            logging.getLogger().info(f"Retrieved configuration {config_id}: {json.dumps(config_data, indent=2)}")
            return config_data
        except Exception as e:
            logging.getLogger().error(f"Error fetching configuration {config_id}: {e}")
            return None

    def getHmdmConfigQrUrl(self):
        config = self.getHmdmConfigurationById(1)
        if not config:
            return None
        qr_key = config.get('qrCodeKey')
        if not qr_key:
            logging.getLogger().error("No qrCodeKey found for configuration 1")
            return None
        return f"{self.BASE_URL}/public/qr/{qr_key}?create=0&useId=imei"

    def updateHmdmConfiguration(self, config_data: dict):
        """
        Update an existing HMDM configuration by merging changes into the existing config.
        """
        if not isinstance(config_data, dict):
            logging.getLogger().error("config_data must be a dict")
            return None

        config_id = config_data.get("id") or config_data.get("configurationId")
        if not config_id:
            logging.getLogger().error("Configuration ID is required to update configuration.")
            return None

        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour mettre à jour la configuration.")
            return None

        # log what we're receiving from frontend
        logging.getLogger().info(f"Received config_data for update: {json.dumps(config_data, indent=2)}")
        
        # first, GET the existing configuration
        existing = self.getHmdmConfigurationById(config_id)
        if not existing:
            logging.getLogger().error(f"Could not fetch existing configuration {config_id}")
            return None

        # merge user changes into existing config
        existing.update(config_data)

        # front uses s but back uses ms
        if 'applicationSettings' in config_data and isinstance(config_data['applicationSettings'], list):
            for incoming_setting in config_data['applicationSettings']:
                for ts_field in ('lastUpdate', 'tempId'):
                    if incoming_setting.get(ts_field):
                        incoming_setting[ts_field] = int(incoming_setting[ts_field] * 1000)

            existing['applicationSettings'] = config_data['applicationSettings']

        logging.getLogger().info(f"Final payload to HMDM (after merge): {json.dumps(existing, indent=2)}")

        url = f"{self.BASE_URL}/private/configurations"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }

        try:
            resp = requests.put(url, headers=headers, json=existing)
            resp.raise_for_status()
            data = resp.json()
            cleaned = data.get('data', data) or {}
            # xmlrpc compatibility
            self._strip_file_last_update(cleaned)
            logging.getLogger().info(f"Configuration {config_id} updated successfully: {json.dumps(cleaned, indent=2)}")
            return cleaned
        except Exception as e:
            logging.getLogger().error(f"Error updating configuration {config_id}: {e}")
            return None

    def copyHmdmConfiguration(self, id, name, description):
        """
        Copy/duplicate an HMDM configuration with a new name.
        
        :param id: Original configuration ID to copy
        :param name: New configuration name
        :param description: New configuration description
        :return: Response from HMDM or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Failed to authenticate for copying configuration.")
            return None

        url = f"{self.BASE_URL}/private/configurations/copy"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }

        payload = {
            "id": int(id),
            "name": name,
            "description": description
        }

        logging.getLogger().info(f"Copying configuration {id} with payload: {json.dumps(payload, indent=2)}")

        try:
            resp = requests.put(url, headers=headers, json=payload)
            resp.raise_for_status()
            result = resp.json()
            logging.getLogger().info(f"Configuration copied successfully: {json.dumps(result, indent=2)}")
            return {"status": "OK", "data": result}
        except Exception as e:
            logging.getLogger().error(f"Error copying configuration {id}: {e}")
            return {"status": "ERROR", "message": str(e)}

    def deleteHmdmDeviceById(self, device_id: int):
        """
        Delete a device from HMDM by its ID.

        :param device_id: The device ID to delete.
        :return: True if deleted, False otherwise.
        """

        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error(
                "Impossible d'authentifier pour supprimer un appareil."
            )
            return False

        url = f"{self.BASE_URL}/private/devices/{device_id}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }

        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()

            logging.getLogger().info(f"Device {device_id} deleted successfully.")
            return True

        except Exception as e:
            logging.getLogger().error(f"Error deleting device {device_id}: {e}")
            return False

    def deleteApplicationById(self, app_id: int):
        """
        Delete an application in HMDM by its ID.

        :param app_id: The application ID to delete.
        :return: Dict { error: bool, message: str }
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour supprimer l'application.")
            return {"error": True, "message": "auth_failed"}

        url = f"{self.BASE_URL}/private/applications/{app_id}"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }

        try:
            resp = requests.delete(url, headers=headers)

            # Parse JSON body if present
            body = None
            try:
                if resp.headers.get("Content-Type", "").startswith("application/json"):
                    body = resp.json()
            except Exception:
                body = None

            # If HMDM returns an explicit error status
            if isinstance(body, dict):
                status_val = str(body.get("status", "")).upper()
                if status_val in ("ERROR", "FAIL", "FAILED") or body.get("error") is True:
                    msg = body.get("message") or body.get("error") or "error"
                    logging.getLogger().error(f"HMDM error deleting app {app_id}: {body}")
                    return {"error": True, "message": msg}

            # HTTP status check
            if resp.status_code not in (200, 204):
                logging.getLogger().warning(
                    f"Unexpected status deleting application {app_id}: {resp.status_code}"
                )
                return {"error": True, "message": f"http_{resp.status_code}"}

            # Verify that app is really gone
            try:
                apps = self.getHmdmApplications() or []
                for app in apps:
                    try:
                        if int(app.get("id")) == int(app_id):
                            logging.getLogger().warning(
                                f"Application {app_id} still present after delete; treating as failure."
                            )
                            return {"error": True, "message": "delete_verification_failed"}
                    except Exception:
                        continue
            except Exception as ve:
                logging.getLogger().warning(
                    f"Could not verify deletion of application {app_id}: {ve}"
                )

            logging.getLogger().info(f"Application {app_id} deleted successfully.")
            return {"error": False, "message": ""}
        except Exception as e:
            logging.getLogger().error(f"Error deleting application {app_id}: {e}")
            return {"error": True, "message": str(e)}

    def getApplicationVersions(self, app_id: int):
        """
        Get the list of versions for a specified application.
        
        :param app_id: Application ID
        :return: List of version dicts or empty list on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate to retrieve application versions.")
            return []

        url = f"{self.BASE_URL}/private/applications/{app_id}/versions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"Application versions fetched successfully for app {app_id}")
            
            versions = data.get("data", [])
            return versions
        except Exception as e:
            logging.getLogger().error(f"Error fetching application versions for app {app_id}: {e}")
            return []

    def getConfigurationNames(self):
        """
        Get the list of available configuration names.

        :return: List of dicts with keys id and name
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate to retrieve configuration names.")
            return []

        url = f"{self.BASE_URL}/private/configurations/list"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            raw_items = data if isinstance(data, list) else data.get("data") or data.get("configurations") or []

            configs = []
            for item in raw_items:
                if isinstance(item, dict):
                    cid = item.get("id") or item.get("configurationId")
                    cname = item.get("name") or item.get("title") or item.get("configurationName")
                    configs.append({"id": cid, "name": cname})
                else:
                    configs.append({"id": None, "name": str(item)})

            logging.getLogger().info("Configuration names fetched successfully")
            return configs
        except Exception as e:
            logging.getLogger().error(f"Error fetching configuration names: {e}")
            return []

    def updateApplicationConfigurations(self, app_id: int, configuration_id: int, configuration_name: str = None):
        """
        Attach a configuration to an application.

        :param app_id: Application ID
        :param configuration_id: Configuration ID to attach
        :param configuration_name: Optional configuration name
        :return: dict result from HMDM
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate to update application configurations.")
            return {"status": "ERROR", "message": "auth_failed"}

        url = f"{self.BASE_URL}/private/applications/configurations"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        # Build a full configurations payload similar to HMDM UI
        try:
            cfg_url = f"{self.BASE_URL}/private/configurations/list"
            cfg_resp = requests.get(cfg_url, headers=headers)
            cfg_resp.raise_for_status()
            cfg_json = cfg_resp.json()
            raw_configs = cfg_json if isinstance(cfg_json, list) else cfg_json.get("data") or cfg_json.get("configurations") or []
        except Exception as e:
            logging.getLogger().error(f"Error fetching configurations list: {e}")
            raw_configs = []

        # Try to fetch application name
        app_name = ""
        try:
            app_url = f"{self.BASE_URL}/private/applications/{app_id}"
            app_resp = requests.get(app_url, headers=headers)
            app_resp.raise_for_status()
            app_json = app_resp.json() or {}
            app_info = app_json.get("data") if isinstance(app_json, dict) and "data" in app_json else app_json
            app_name = app_info.get("applicationName") or app_info.get("name") or app_info.get("title") or ""
        except Exception:
            app_name = ""

        configurations_payload = []

        for item in raw_configs:
            try:
                cfg_id = item.get("id") or item.get("configurationId")
                cfg_name = item.get("name") or item.get("title") or item.get("configurationName") or ""
                customer_id = item.get("customerId") or item.get("customerid") or item.get("customer") or None
                latest_version = item.get("latestVersionText") or item.get("latestVersion") or "1"
                common = item.get("common", False)

                # Check if this app is already linked to this configuration
                mapping_id = None
                current_mapping = None
                if cfg_id is not None:
                    try:
                        apps_for_cfg = self.getHmdmConfigurationApplications(int(cfg_id))
                        for app_entry in apps_for_cfg:
                            app_entry_app_id = app_entry.get("applicationId") or app_entry.get("id") or None
                            if app_entry_app_id is None and isinstance(app_entry, dict) and app_entry.get("application"):
                                app_entry_app_id = app_entry.get("application").get("id")
                            if app_entry_app_id is not None and int(app_entry_app_id) == int(app_id):
                                mapping_id = app_entry.get("id") or app_entry.get("configurationApplicationId") or None
                                current_mapping = app_entry
                                break
                    except Exception:
                        mapping_id = None

                # Determine action and remove flag
                if cfg_id is not None and int(cfg_id) == int(configuration_id):
                    action = 0
                    remove_flag = False
                else:
                    if current_mapping:
                        action = 2
                        remove_flag = True
                    else:
                        action = 0
                        remove_flag = False

                cfg_entry = {
                    "id": mapping_id,
                    "customerId": customer_id,
                    "configurationId": cfg_id,
                    "configurationName": cfg_name,
                    "action": action,
                    "applicationId": app_id,
                    "applicationName": app_name,
                    "common": common,
                    "currentVersionText": (current_mapping.get("currentVersionText") if current_mapping else None),
                    "latestVersionText": latest_version,
                    "notify": (current_mapping.get("notify") if current_mapping else True),
                    "outdated": (current_mapping.get("outdated") if current_mapping else False),
                    "remove": remove_flag,
                    "showIcon": False,
                }
                configurations_payload.append(cfg_entry)
            except Exception:
                logging.getLogger().exception(f"Failed to build configuration entry for item: {item}")

        payload = {
            "applicationId": app_id,
            "configurations": configurations_payload,
        }

        # Sanitize payload for XML-RPC if needed (avoid large int overflow)
        try:
            payload_to_send = self._sanitize_for_xmlrpc(payload)
        except Exception:
            payload_to_send = payload

        # Log the payload sent to HMDM for debugging
        try:
            logging.getLogger().info("=== UPDATE APPLICATION CONFIGURATIONS PAYLOAD ===")
            logging.getLogger().info(json.dumps(payload_to_send, indent=2, ensure_ascii=False))
            logging.getLogger().info("=== END PAYLOAD ===")
        except Exception:
            logging.getLogger().exception("Failed to log update payload")

        try:
            resp = requests.post(url, headers=headers, json=payload_to_send)
            resp.raise_for_status()
            data = resp.json()

            # Sanitize response before returning
            try:
                data = self._sanitize_for_xmlrpc(data)
            except Exception:
                pass

            logging.getLogger().info(f"Configuration {configuration_id} attached to application {app_id}")
            return data if isinstance(data, dict) else {"status": "OK"}
        except Exception as e:
            logging.getLogger().error(f"Error updating configurations for application {app_id} with configuration {configuration_id}: {e}")
            return {"status": "ERROR", "message": str(e)}

    def deleteHmdmGroupById(self, group_id):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible to authenticate to delete group.")
            return False

        group_id = int(group_id)
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}"
        }

        devices = self.getHmdmDevices()
        url_devices = f"{self.BASE_URL}/private/devices"

        for device in devices:
            device_groups = device.get('groups', [])
            group_ids = [g.get('id') for g in device_groups if isinstance(g, dict)]
            if group_id not in group_ids:
                continue
            new_groups = [g for g in device_groups if g.get('id') != group_id]
            update_payload = {
                "id": device['id'],
                "number": device['number'],
                "configurationId": device['configurationId'],
                "groups": new_groups
            }
            if device.get('description'):
                update_payload['description'] = device['description']
            if device.get('imei'):
                update_payload['imei'] = device['imei']
            if device.get('phone'):
                update_payload['phone'] = device['phone']
            try:
                resp = requests.put(url_devices, json=update_payload, headers=headers)
                resp.raise_for_status()
            except Exception as e:
                logging.getLogger().warning(f"Could not update device {device.get('number')} during group deletion: {e}")

        url = f"{self.BASE_URL}/private/groups/{group_id}"
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            logging.getLogger().info(f"Group {group_id} deleted successfully.")
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting group {group_id}: {e}")
            return False

    def sendHmdmMessage(self, scope, device_number="", group_id="", configuration_id="", message=""):
        """
        Send a message to devices, groups, configurations, or all devices via HMDM.
        
        :param scope: One of: 'device', 'group', 'configuration', 'all_devices'
        :param device_number: Device number (for device scope)
        :param group_id: Group ID (for group scope)
        :param configuration_id: Configuration ID (for configuration scope)
        :param message: Message text to send
        :return: Response from HMDM or error dict
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible to authenticate to send message.")
            return {"status": "error", "message": "Authentication failed"}

        url = f"{self.BASE_URL}/plugins/messaging/private/send"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        payload = {
            "scope": "",
            "deviceNumber": "",
            "groupId": "",
            "configurationId": "",
            "message": message
        }

        if scope == "device":
            payload["scope"] = "device"
            payload["deviceNumber"] = device_number
        elif scope == "group":
            payload["scope"] = "group"
            payload["groupId"] = int(group_id)
        elif scope == "configuration":
            payload["scope"] = "configuration"
            payload["configurationId"] = int(configuration_id)
        elif scope == "all_devices":
            payload["scope"] = "all"
        else:
            return {"status": "error", "message": "Invalid scope"}

        try:
            logging.getLogger().info(f"Sending message via HMDM: {json.dumps(payload)}")
            resp = requests.post(url, json=payload, headers=headers)
            logging.getLogger().info(f"HMDM send message HTTP status: {resp.status_code}")
            logging.getLogger().info(f"HMDM send message raw response: {resp.text}")
            
            resp.raise_for_status()
            resp_json = resp.json()
            logging.getLogger().info(f"Message sent successfully: {json.dumps(resp_json)}")
            return resp_json
        except Exception as e:
            logging.getLogger().error(f"Error sending message: {e}")
            return {"status": "error", "message": str(e)}
        
    def sendHmdmPushMessage(self, scope, message_type="", payload="", device_number="", group_id="", configuration_id=""):
        """
        Send a push message to devices, groups, configurations, or all devices via HMDM.
        
        :param scope: One of: 'device', 'group', 'configuration', 'all_devices'
        :param message_type: Type of push message (e.g., configUpdated, runApp, etc.)
        :param payload: Payload/content of the push message
        :param device_number: Device number (for device scope)
        :param group_id: Group ID (for group scope)
        :param configuration_id: Configuration ID (for configuration scope)
        :return: Response from HMDM or error dict
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible to authenticate to send push message.")
            return {"status": "error", "message": "Authentication failed"}

        url = f"{self.BASE_URL}/plugins/push/private/send"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        api_payload = {
            "scope": "",
            "deviceNumber": "",
            "groupId": "",
            "configurationId": "",
            "messageType": message_type,
            "customMessageType": "",
            "payload": payload
        }

        if scope == "device":
            api_payload["scope"] = "device"
            api_payload["deviceNumber"] = device_number
        elif scope == "group":
            api_payload["scope"] = "group"
            api_payload["groupId"] = int(group_id)
        elif scope == "configuration":
            api_payload["scope"] = "configuration"
            api_payload["configurationId"] = int(configuration_id)
        elif scope == "all_devices":
            api_payload["scope"] = "all"
        else:
            return {"status": "error", "message": "Invalid scope"}

        try:
            logging.getLogger().info(f"Sending push message via HMDM: {json.dumps(api_payload)}")
            resp = requests.post(url, json=api_payload, headers=headers)
            logging.getLogger().info(f"HMDM send push message HTTP status: {resp.status_code}")
            logging.getLogger().info(f"HMDM send push message raw response: {resp.text}")
            
            resp.raise_for_status()
            resp_json = resp.json()
            logging.getLogger().info(f"Push message sent successfully: {json.dumps(resp_json)}")
            return resp_json
        except Exception as e:
            logging.getLogger().error(f"Error sending push message: {e}")
            return {"status": "error", "message": str(e)}
    def getHmdmDeviceLogs(self, device_number="", package_id="", severity="-1", page_size=50, page_num=1):
        """
        Search device logs via HMDM.
        Endpoint: /plugins/devicelog/log/private/search
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate for device logs search.")
            return []

        url = f"{self.BASE_URL}/plugins/devicelog/log/private/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        payload = {
            "pageSize": page_size,
            "pageNum": page_num
        }
        if device_number:
            payload["deviceFilter"] = device_number
        if package_id:
            payload["applicationFilter"] = package_id
        try:
            sev = int(severity)
        except Exception:
            sev = -1
        payload["severity"] = sev

        logging.getLogger().info(f"[getHmdmDeviceLogs] url={url} payload={payload}")
        try:
            resp = requests.post(url, json=payload, headers=headers)
            logging.getLogger().info(f"[getHmdmDeviceLogs] HTTP {resp.status_code} body={resp.text[:500]}")
            resp.raise_for_status()
            data = resp.json()
            items = data.get("data", {}).get("items", [])
            logging.getLogger().info(f"[getHmdmDeviceLogs] got {len(items)} items")
            if items:
                logging.getLogger().info(f"[getHmdmDeviceLogs] first item keys: {list(items[0].keys())}")
            result = []
            for m in items:
                result.append({
                    "device": m.get("deviceNumber") or m.get("device"),
                    "time": (m.get("createTime") or m.get("ts") or m.get("time") or 0) // 1000,
                    "package": m.get("applicationPkg") or m.get("package") or m.get("packageName") or "",
                    "severity": m.get("severity"),
                    "message": m.get("message") or m.get("text") or "",
                })
            return result
        except Exception as e:
            logging.getLogger().error(f"[getHmdmDeviceLogs] Error: {e}")
            return []

    def exportHmdmDeviceLogs(self, device_number="", app_id="", severity="-1"):
        """
        Export device logs via HMDM.
        Endpoint: /plugins/devicelog/log/private/search/export
        Returns dict with 'content' (binary) or error.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate for device logs export.")
            return {"status": "error", "message": "Authentication failed"}

        url = f"{self.BASE_URL}/plugins/devicelog/log/private/search/export"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            sev = int(severity)
        except Exception:
            sev = -1

        payload = {
            "pageNum": 1,
            "pageSize": 50,
            "deviceFilter": device_number or "",
            "applicationFilter": app_id,
            "severity": sev,
            "messageFilter": "",
            "dateFrom": None,
            "dateTo": None,
            "sortValue": "createTime"
        }

        try:
            resp = requests.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return {"status": "OK", "content": resp.content}
        except Exception as e:
            logging.getLogger().error(f"Error exporting device logs: {e}")
            return {"status": "error", "message": str(e)}

    def searchHmdmAppPackages(self, filter_text=""):
        """Autocomplete for app package names using /private/applications/autocomplete (POST body = filter string).
        Response: { 'status': 'OK', 'data': [ { 'id': int, 'name': str }, ... ] }
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Unable to authenticate for app package search.")
            return []

        url = f"{self.BASE_URL}/private/applications/autocomplete"
        headers = {"Content-Type": "text/plain", "Authorization": f"Bearer {hmtoken}"}
        body = filter_text or ""
        
        try:
            resp = requests.post(url, data=body, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            
            # Extract data array from response
            items = data.get("data", []) if isinstance(data, dict) else []
            
            packages = []
            f = (filter_text or "").lower()
            for item in items:
                if isinstance(item, dict):
                    pkg = item.get("name", "")
                    if pkg and f in pkg.lower():
                        packages.append({
                            "id": item.get("id"),
                            "name": pkg
                        })
                        if len(packages) >= 7:
                            break
            
            return packages
        except Exception as e:
            logging.getLogger().error(f"Error searching app packages: {e}")
            return []

    def addHmdmApplication(self, app_data: dict):
        """
        Create or update an application in HMDM, with icon upload support.

        If app_data contains 'icon_upload_path' and 'icon_upload_name', upload the icon
        to HMDM and set the icon filename in the payload.
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible d'authentifier pour ajouter/modifier l'application.")
            return None

        # Icon uploads are no longer handled server-side. If callers still provide
        # icon_upload_* fields they will be ignored. Use `iconText` or `showIcon`
        # flags in the payload instead.

        # Build payload strictly per type, only relevant fields
        app_type = app_data.get("type", "")
        payload = {
            "action": 0,
            "type": app_type,
            "name": app_data.get("name", ""),
        }

        # If ID is provided, include it for update operation
        if app_data.get("id"):
            payload["id"] = app_data["id"]

        if app_type == "app":
            if app_data.get("pkg"):
                payload["pkg"] = app_data["pkg"]
            if app_data.get("version"):
                payload["version"] = app_data["version"]
            # System flag: only send if provided
            if app_data.get("system"):
                payload["system"] = True
            
            if app_data.get("arch"):
                payload["arch"] = app_data["arch"]
            
            if app_data.get("url"):
                payload["url"] = app_data["url"]

            # Include filePath key when provided by caller (even if None)
            # Some HMDM endpoints expect the key to exist (can be null).
            if "filePath" in app_data:
                payload["filePath"] = app_data.get("filePath")
            
            # Run options
            if app_data.get("runAfterInstall"):
                payload["runAfterInstall"] = True
            if app_data.get("runAtBoot"):
                payload["runAtBoot"] = True
            # Optional versionCode from APK metadata
            if app_data.get("versionCode"):
                payload["versionCode"] = app_data["versionCode"]
            # If provided, include usedVersionId to keep HMDM version tracking consistent
            # Preserve usedVersionId and mirror it to latestVersion to match HMDM UI payload
            if app_data.get("usedVersionId") is not None:
                try:
                    uvid = int(app_data.get("usedVersionId"))
                    payload["usedVersionId"] = uvid
                    payload["latestVersion"] = uvid
                except Exception:
                    payload["usedVersionId"] = app_data.get("usedVersionId")
                    payload["latestVersion"] = app_data.get("usedVersionId")

        elif app_type == "web":
            if app_data.get("url"):
                payload["url"] = app_data["url"]
            if app_data.get("useKiosk"):
                payload["useKiosk"] = True

        elif app_type == "intent":
            if app_data.get("action"):
                payload["intent"] = app_data["action"]

        # Common optional icon fields
        if app_data.get("iconText"):
            payload["iconText"] = app_data["iconText"]
        if app_data.get("showIcon"):
            payload["showIcon"] = True
        icon_id = app_data.get("iconId")
        if icon_id:
            payload["iconId"] = icon_id

        # Select endpoint based on app type
        endpoint = "android" if app_type == "app" else "web"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {hmtoken}",
        }

        # For Android apps, validate package first (required by HMDM)
        if app_type == "app" and app_data.get("pkg"):
            validate_url = f"{self.BASE_URL}/private/applications/validatePkg"
            try:
                logging.getLogger().info(f"Validating package with full payload")
                validate_resp = requests.put(validate_url, json=payload, headers=headers)
                logging.getLogger().info(f"Validation HTTP status: {validate_resp.status_code}")
                logging.getLogger().info(f"Validation response: {validate_resp.text}")
                if validate_resp.status_code != 200:
                    logging.getLogger().error(f"Package validation failed: {validate_resp.text}")
                    return None
            except Exception as e:
                logging.getLogger().error(f"Error validating package: {e}")
                return None

        url = f"{self.BASE_URL}/private/applications/{endpoint}"

        # If updating an existing application, fetch its current data and
        # merge it with the form-provided fields so the payload contains
        # unchanged fields from HMDM and only overrides with the new values.
        if app_data.get("id"):
            try:
                app_id = app_data.get("id")
                get_url = f"{self.BASE_URL}/private/applications/{app_id}"
                logging.getLogger().info(f"Fetching existing application {app_id} from HMDM to merge payload")
                get_resp = requests.get(get_url, headers=headers)
                get_resp.raise_for_status()
                get_json = get_resp.json() if get_resp.text else {}
                existing = None
                if isinstance(get_json, dict) and "data" in get_json:
                    existing = get_json.get("data") or {}
                else:
                    existing = get_json or {}

                if isinstance(existing, dict) and existing:
                    merged = existing.copy()
                    # Overlay form-provided payload keys onto existing data
                    for k, v in payload.items():
                        merged[k] = v
                    payload = merged
                    logging.getLogger().info(f"Final merged payload: {json.dumps(payload)}")
                else:
                    logging.getLogger().info("No existing application data returned; using form payload as-is")
            except Exception as e:
                logging.getLogger().warning(f"Could not fetch/merge existing application data: {e}")

        try:
            logging.getLogger().info(f"Sending application payload to HMDM: {json.dumps(payload)}")
            resp = requests.put(url, json=payload, headers=headers)
            logging.getLogger().info(f"HMDM HTTP status: {resp.status_code}")
            logging.getLogger().info(f"HMDM raw response: {resp.text}")
            resp.raise_for_status()
            try:
                resp_json = resp.json()
            except Exception:
                logging.getLogger().error("Failed to decode HMDM response as JSON")
                return None

            logging.getLogger().info(f"HMDM response: {json.dumps(resp_json)}")
            if resp_json.get("status") == "OK":
                resp_json["message"] = resp_json.get("message") or ""
                resp_json["data"] = resp_json.get("data") or {}
                logging.getLogger().info("Application added/updated successfully in HMDM.")
                return resp_json
            else:
                logging.getLogger().error(f"HMDM returned error: {resp_json.get('message', 'Unknown error')}")
                return None
        except Exception as e:
            logging.getLogger().error(f"Error adding/updating application: {e}")
            return None   

    def _sanitize_for_xmlrpc(self, obj):
        """Recursively cast big ints to strings to avoid XML-RPC overflow."""
        limit = 2**31 - 1
        if isinstance(obj, dict):
            return {k: self._sanitize_for_xmlrpc(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._sanitize_for_xmlrpc(v) for v in obj]
        if isinstance(obj, int) and (obj > limit or obj < -limit):
            return str(obj)
        return obj

    def uploadWebUiFiles(self, file_path: str, file_name: str, mime_type: str = "application/octet-stream"):
        """
        Upload a file to HMDM via /private/web-ui-files.
        
        Returns sanitized HMDM response dict containing serverPath, fileDetails, etc., or error dict.
        """
        logger.info(f"[uploadWebUiFiles] === START ===")
        logger.info(f"[uploadWebUiFiles] file_path: {file_path}")
        logger.info(f"[uploadWebUiFiles] file_name: {file_name}")
        logger.info(f"[uploadWebUiFiles] mime_type: {mime_type}")
        
        hmtoken = self.authenticate()
        if hmtoken is None:
            logger.error("[uploadWebUiFiles] Unable to authenticate.")
            return {"status": "error", "message": "Authentication failed"}
        
        logger.info("[uploadWebUiFiles] Authentication successful")

        url = f"{self.BASE_URL}/private/web-ui-files"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        logger.info(f"[uploadWebUiFiles] Target URL: {url}")

        try:
            logger.info(f"[uploadWebUiFiles] Sending multipart request with file")
            with open(file_path, "rb") as fh:
                files = {"file": (file_name, fh, mime_type)}
                logger.info(f"[uploadWebUiFiles] File opened: {file_name} (MIME: {mime_type})")
                resp = requests.post(url, headers=headers, files=files)

            logger.info(f"[uploadWebUiFiles] HTTP status code: {resp.status_code}")
            logger.info(f"[uploadWebUiFiles] Response headers: {dict(resp.headers)}")
            logger.info(f"[uploadWebUiFiles] Response body: {resp.text}")
            
            resp.raise_for_status()
            logger.info(f"[uploadWebUiFiles] HTTP request successful")

            resp_json = resp.json() if resp.text else {"status": "OK", "data": {}}
            logger.info(f"[uploadWebUiFiles] Response JSON before sanitization: {json.dumps(resp_json, indent=2)}")
            
            resp_json = self._sanitize_for_xmlrpc(resp_json)
            logger.info(f"[uploadWebUiFiles] Response JSON after sanitization: {json.dumps(resp_json, indent=2)}")

            if resp_json.get("status") == "OK":
                logger.info(f"[uploadWebUiFiles] === SUCCESS === File uploaded")
                return resp_json
            
            logger.error(f"[uploadWebUiFiles] Status is not OK: {resp_json.get('status')}, message: {resp_json.get('message')}")
            return {"status": "error", "message": resp_json.get("message", "Unknown error"), "raw": resp_json}

        except FileNotFoundError:
            logger.error(f"[uploadWebUiFiles] File not found: {file_path}")
            return {"status": "error", "message": "File not found"}
        except Exception as e:
            logger.error(f"[uploadWebUiFiles] Exception occurred: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}

    def getHmdmGroups(self):
        """
        Fetch all groups from HMDM.
        
        :return: List of group objects with id and name
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible to authenticate to retrieve groups.")
            return []

        url = f"{self.BASE_URL}/private/groups/search"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            logging.getLogger().info(f"Groups fetched successfully")
            
            groups = data.get("data", [])
            return groups
        except Exception as e:
            logging.getLogger().error(f"Error fetching groups: {e}")
            return []

    def addHmdmGroup(self, name, group_id=None, customer_id=None, common=None):
        """
        Create or update a group in HMDM.
        
        :param name: Group name (required)
        :param group_id: Group ID for updates (optional)
        :param customer_id: Customer ID (optional)
        :param common: Common flag (optional)
        :return: Response from HMDM or None on error
        """
        logging.getLogger().info(
            f"addHmdmGroup called with name={name!r}, group_id={group_id}, customer_id={customer_id}, common={common}"
        )
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Impossible to authenticate to create/update group.")
            return None

        url = f"{self.BASE_URL}/private/groups"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        group_data = {
            "name": name
        }
        
        if group_id is not None and str(group_id).strip():
            group_data["id"] = int(group_id)

        if customer_id is not None and str(customer_id).strip():
            group_data["customerId"] = int(customer_id)

        if common is not None:
            common_value = common
            if isinstance(common_value, str):
                common_value = common_value.lower() not in ("false", "0", "")
            group_data["common"] = bool(common_value)

        try:
            action = "Updating" if group_id else "Creating"
            logging.getLogger().info(f"{action} group in HMDM: {json.dumps(group_data, indent=2)}")
            resp = requests.put(url, json=group_data, headers=headers)
            resp.raise_for_status()
            
            resp_json = resp.json()
            resp_json["message"] = resp_json.get("message") or ""
            resp_json["data"] = resp_json.get("data") or {}
            
            logging.getLogger().info(f"Group '{name}' {action.lower()}d successfully in HMDM.")
            return resp_json
        except Exception as e:
            action = "updating" if group_id else "creating"
            logging.getLogger().error(f"Error {action} group '{name}': {e} {group_data}")

    # ------------------------------------------------------------------ #
    # Contacts plugin                                                       #
    # ------------------------------------------------------------------ #

    def getHmdmContactsConfig(self, configuration_id: int):
        """
        Fetch the contacts sync config for a device configuration.

        GET /rest/plugins/contacts/private/config/{configurationId}

        :param configuration_id: HMDM configuration ID
        :return: ContactsConfig dict or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when fetching contacts config.")
            return None

        url = f"{self.BASE_URL}/plugins/contacts/private/config/{configuration_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            result = data.get("data", data)
            if result is None:
                # No config yet — return sensible defaults
                return {
                    "configurationId": configuration_id,
                    "url": "",
                    "login": "",
                    "password": "",
                    "accountType": "com.android.contacts",
                    "syncInterval": 60,
                    "wipeContacts": False
                }
            logging.getLogger().info(f"Contacts config for configuration {configuration_id} fetched.")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error fetching contacts config for configuration {configuration_id}: {e}")
            return None

    def saveHmdmContactsConfig(self, config_data: dict):
        """
        Save (create or update) the contacts sync config for a device configuration.

        PUT /rest/plugins/contacts/private/config

        :param config_data: dict matching ContactsConfig schema
        :return: {"status": "OK"} on success or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when saving contacts config.")
            return None

        url = f"{self.BASE_URL}/plugins/contacts/private/config"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            logging.getLogger().info(f"Saving contacts config: {json.dumps(config_data, indent=2)}")
            resp = requests.put(url, headers=headers, json=config_data)
            resp.raise_for_status()
            result = resp.json()
            logging.getLogger().info(f"Contacts config saved successfully.")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error saving contacts config: {e}")
            return None

    def exportHmdmDevices(self, group_id=None, configuration_id=None, filter_text=None, columns=None):
        """
        Export devices to CSV.

        POST /rest/plugins/deviceexport/private/export

        :param group_id: Optional group ID filter
        :param configuration_id: Optional configuration ID filter
        :param filter_text: Optional text search filter
        :param columns: List of column names to export
        :return: CSV content as string or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when exporting devices.")
            return None

        url = f"{self.BASE_URL}/plugins/deviceexport/private/export"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        if columns is None:
            columns = ["description", "configuration", "imei", "phone", "groups", "custom1", "custom2", "custom3"]

        payload = {
            "groupId": group_id,
            "configurationId": configuration_id,
            "filter": filter_text,
            "columns": columns
        }

        try:
            logging.getLogger().info(f"Exporting devices with filters: {json.dumps(payload, indent=2)}")
            resp = requests.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            csv_content = resp.content.decode('utf-8-sig')
            logging.getLogger().info(f"Devices exported successfully ({len(csv_content)} bytes)")
            return csv_content
        except Exception as e:
            logging.getLogger().error(f"Error exporting devices: {e}")
            return None

    def importHmdmDevices(self, csv_content: str):
        """
        Import devices from CSV.

        POST /rest/plugins/deviceexport/private/import

        :param csv_content: CSV file content as string
        :return: dict with keys: created, updated, skipped, errors or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when importing devices.")
            return None

        url = f"{self.BASE_URL}/plugins/deviceexport/private/import"
        headers = {"Content-Type": "text/plain; charset=UTF-8", "Authorization": f"Bearer {hmtoken}"}

        try:
            logging.getLogger().info(f"Importing devices from CSV ({len(csv_content)} bytes)")
            resp = requests.post(url, headers=headers, data=csv_content.encode('utf-8'))
            resp.raise_for_status()
            result = resp.json()
            if result.get("status") == "OK":
                data = result.get("data", {})
                logging.getLogger().info(f"Devices imported: {data.get('created', 0)} created, {data.get('updated', 0)} updated, {data.get('skipped', 0)} skipped")
                return data
            else:
                logging.getLogger().error(f"Import failed: {result.get('message', 'Unknown error')}")
                return None
        except Exception as e:
            logging.getLogger().error(f"Error importing devices: {e}")
            return None

    def getPhotosSettings(self):
        """
        Get photo upload settings for current customer.

        GET /rest/plugins/photos/private/settings

        :return: dict with settings or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when getting photos settings.")
            return None

        url = f"{self.BASE_URL}/plugins/photos/private/settings"
        headers = {"Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            if result.get("status") == "OK":
                return result.get("data", {})
            return None
        except Exception as e:
            logging.getLogger().error(f"Error getting photos settings: {e}")
            return None

    def savePhotosSettings(self, settings_data: dict):
        """
        Save photo upload settings.

        PUT /rest/plugins/photos/private/settings

        :param settings_data: dict with settings
        :return: dict with status or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when saving photos settings.")
            return None

        url = f"{self.BASE_URL}/plugins/photos/private/settings"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.put(url, headers=headers, json=settings_data)
            resp.raise_for_status()
            result = resp.json()
            logging.getLogger().info("Photos settings saved successfully")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error saving photos settings: {e}")
            return None

    def listPhotos(self, device_number=None, date_from=None, date_to=None, page_num=0, page_size=50):
        """
        List uploaded photos with filtering and pagination.

        POST /rest/plugins/photos/private/list

        :param device_number: filter by device (optional)
        :param date_from: timestamp in milliseconds (optional)
        :param date_to: timestamp in milliseconds (optional)
        :param page_num: page number (0-indexed)
        :param page_size: items per page
        :return: dict with items and totalCount, or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when listing photos.")
            return None

        url = f"{self.BASE_URL}/plugins/photos/private/list"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        payload = {
            "pageNum": page_num,
            "pageSize": page_size
        }

        if device_number:
            payload["deviceNumber"] = device_number
        if date_from:
            payload["dateFrom"] = date_from
        if date_to:
            payload["dateTo"] = date_to

        try:
            resp = requests.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            result = resp.json()
            if result.get("status") == "OK":
                data = result.get("data", {})
                return self.convert_large_ints(data)
            return None
        except Exception as e:
            logging.getLogger().error(f"Error listing photos: {e}")
            return None

    def deletePhoto(self, photo_id: int):
        """
        Delete a photo.

        DELETE /rest/plugins/photos/private/photo/{id}

        :param photo_id: photo ID
        :return: dict with status or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when deleting photo.")
            return None

        url = f"{self.BASE_URL}/plugins/photos/private/photo/{photo_id}"
        headers = {"Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            logging.getLogger().info(f"Photo {photo_id} deleted successfully")
            return result
        except Exception as e:
            logging.getLogger().error(f"Error deleting photo {photo_id}: {e}")
            return None

    def getPhotoFile(self, photo_id: int, is_thumb: bool = False):
        """
        Get photo file content.

        GET /rest/plugins/photos/private/photo/{id}/file

        :param photo_id: photo ID
        :param is_thumb: request thumbnail instead of full image
        :return: dict with 'content' (base64), 'contentType', or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when getting photo file.")
            return None

        url = f"{self.BASE_URL}/plugins/photos/private/photo/{photo_id}/file"
        if is_thumb:
            url += "?thumb=true"

        headers = {"Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            import base64
            content_type = resp.headers.get('Content-Type', 'image/jpeg')
            content_b64 = base64.b64encode(resp.content).decode('utf-8')
            return {
                'content': content_b64,
                'contentType': content_type
            }
        except Exception as e:
            logging.getLogger().error(f"Error getting photo file {photo_id}: {e}")
            return None

    def startRemoteControlSession(self, device_number):
        """
        Start a remote control session for the given device.

        POST /rest/plugins/remotecontrol/private/sessions/{deviceNumber}/start

        :param device_number: Device identifier
        :return: dict with id, token, deviceNumber, status or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when starting remote control session.")
            return None

        url = f"{self.BASE_URL}/plugins/remotecontrol/private/sessions/{device_number}/start"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.post(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == "OK":
                return self.convert_large_ints(data.get("data", {}))
            logging.getLogger().error(f"Remote control start failed: {data}")
            return None
        except Exception as e:
            logging.getLogger().error(f"Error starting remote control session for {device_number}: {e}")
            return None

    def stopRemoteControlSession(self, session_id):
        """
        Stop a remote control session.

        POST /rest/plugins/remotecontrol/private/sessions/{sessionId}/stop

        :param session_id: Session ID returned by startRemoteControlSession
        :return: True on success, False on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when stopping remote control session.")
            return False

        url = f"{self.BASE_URL}/plugins/remotecontrol/private/sessions/{session_id}/stop"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.post(url, headers=headers)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error stopping remote control session {session_id}: {e}")
            return False

    def getNetfilterSettings(self):
        """
        Get network filtering settings for the customer.

        GET /rest/plugins/netfilter/private/settings

        :return: dict with enabled, filterMode, or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when getting netfilter settings.")
            return None

        url = f"{self.BASE_URL}/plugins/netfilter/private/settings"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == "OK":
                return self.convert_large_ints(data.get("data", {}))
            return None
        except Exception as e:
            logging.getLogger().error(f"Error getting netfilter settings: {e}")
            return None

    def saveNetfilterSettings(self, enabled, filter_mode):
        """
        Save network filtering settings.

        PUT /rest/plugins/netfilter/private/settings

        :param enabled: bool
        :param filter_mode: str 'BLOCKLIST' or 'ALLOWLIST'
        :return: True on success, False on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when saving netfilter settings.")
            return False

        url = f"{self.BASE_URL}/plugins/netfilter/private/settings"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        payload = {"enabled": bool(enabled), "filterMode": filter_mode}

        try:
            resp = requests.put(url, headers=headers, json=payload)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error saving netfilter settings: {e}")
            return False

    def getNetfilterRules(self):
        """
        Get all domain filter rules.

        GET /rest/plugins/netfilter/private/rules

        :return: list of rule dicts, or empty list on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when getting netfilter rules.")
            return []

        url = f"{self.BASE_URL}/plugins/netfilter/private/rules"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == "OK":
                return self.convert_large_ints(data.get("data", []))
            return []
        except Exception as e:
            logging.getLogger().error(f"Error getting netfilter rules: {e}")
            return []

    def addNetfilterRule(self, domain, rule_type):
        """
        Add a new domain filter rule.

        POST /rest/plugins/netfilter/private/rules

        :param domain: str, domain or wildcard pattern
        :param rule_type: str 'BLOCK' or 'ALLOW'
        :return: created rule dict or None on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when adding netfilter rule.")
            return None

        url = f"{self.BASE_URL}/plugins/netfilter/private/rules"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        payload = {"domain": domain, "ruleType": rule_type}

        try:
            resp = requests.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == "OK":
                return self.convert_large_ints(data.get("data", {}))
            logging.getLogger().error(f"Add netfilter rule failed: {data}")
            return None
        except Exception as e:
            logging.getLogger().error(f"Error adding netfilter rule: {e}")
            return None

    def updateNetfilterRule(self, rule_id, domain, rule_type, enabled):
        """
        Update an existing domain filter rule.

        PUT /rest/plugins/netfilter/private/rules/{id}

        :param rule_id: int rule ID
        :param domain: str
        :param rule_type: str 'BLOCK' or 'ALLOW'
        :param enabled: bool
        :return: True on success, False on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when updating netfilter rule.")
            return False

        url = f"{self.BASE_URL}/plugins/netfilter/private/rules/{rule_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        payload = {"domain": domain, "ruleType": rule_type, "enabled": bool(enabled)}

        try:
            resp = requests.put(url, headers=headers, json=payload)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error updating netfilter rule {rule_id}: {e}")
            return False

    def deleteNetfilterRule(self, rule_id):
        """
        Delete a domain filter rule permanently.

        DELETE /rest/plugins/netfilter/private/rules/{id}

        :param rule_id: int rule ID
        :return: True on success, False on error
        """
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when deleting netfilter rule.")
            return False

        url = f"{self.BASE_URL}/plugins/netfilter/private/rules/{rule_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}

        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting netfilter rule {rule_id}: {e}")
            return False

    # ------------------------------------------------------------------ #
    # Netfilter profiles                                                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _sanitize_profile(p):
        """Convert fields that exceed XML-RPC 32-bit int limits to strings."""
        if isinstance(p, dict):
            for key in ('createdAt',):
                if key in p and isinstance(p[key], int):
                    p[key] = str(p[key])
        return p

    def getNetfilterProfiles(self):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when listing netfilter profiles.")
            return None
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            profiles = resp.json().get("data", [])
            return [self._sanitize_profile(p) for p in profiles]
        except Exception as e:
            logging.getLogger().error(f"Error listing netfilter profiles: {e}")
            return None

    def createNetfilterProfile(self, name, filter_mode):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when creating netfilter profile.")
            return None
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.post(url, headers=headers, json={"name": name, "filterMode": filter_mode})
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") != "OK":
                logging.getLogger().error(f"Create netfilter profile failed: {data}")
                return None
            return self._sanitize_profile(data.get("data") or {})
        except Exception as e:
            logging.getLogger().error(f"Error creating netfilter profile: {e}")
            return None

    def updateNetfilterProfile(self, profile_id, name, filter_mode, enabled):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when updating netfilter profile.")
            return False
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.put(url, headers=headers, json={
                "name": name,
                "filterMode": filter_mode,
                "enabled": bool(enabled),
            })
            resp.raise_for_status()
            return resp.json().get("status") == "OK"
        except Exception as e:
            logging.getLogger().error(f"Error updating netfilter profile {profile_id}: {e}")
            return False

    def deleteNetfilterProfile(self, profile_id):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when deleting netfilter profile.")
            return False
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting netfilter profile {profile_id}: {e}")
            return False

    def getNetfilterProfileRules(self, profile_id):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when listing profile rules.")
            return None
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}/rules"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            rules = resp.json().get("data", [])
            return [self._sanitize_profile(r) for r in rules]
        except Exception as e:
            logging.getLogger().error(f"Error listing rules for profile {profile_id}: {e}")
            return None

    def addNetfilterProfileRule(self, profile_id, domain, rule_type):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when adding profile rule.")
            return None
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}/rules"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.post(url, headers=headers, json={"domain": domain, "ruleType": rule_type})
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") != "OK":
                logging.getLogger().error(f"Add profile rule failed: {data}")
                return None
            return self._sanitize_profile(data.get("data") or {})
        except Exception as e:
            logging.getLogger().error(f"Error adding rule to profile {profile_id}: {e}")
            return None

    def deleteNetfilterProfileRule(self, profile_id, rule_id):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when deleting profile rule.")
            return False
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}/rules/{rule_id}"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.delete(url, headers=headers)
            resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error deleting rule {rule_id} from profile {profile_id}: {e}")
            return False

    def getNetfilterProfileConfigs(self, profile_id):
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when listing profile configs.")
            return None
        url = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}/configs"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            resp = requests.get(url, headers=headers)
            resp.raise_for_status()
            return resp.json().get("data", [])
        except Exception as e:
            logging.getLogger().error(f"Error listing configs for profile {profile_id}: {e}")
            return None

    def setNetfilterProfileConfigs(self, profile_id, config_ids):
        """Replace config assignments: add new ones, remove removed ones."""
        hmtoken = self.authenticate()
        if hmtoken is None:
            logging.getLogger().error("Authentication failed when setting profile configs.")
            return False

        current = self.getNetfilterProfileConfigs(profile_id)
        if current is None:
            current = []

        current_set = set(int(x) for x in current)
        new_set = set(int(x) for x in config_ids)
        to_add = new_set - current_set
        to_remove = current_set - new_set

        base = f"{self.BASE_URL}/plugins/netfilter/private/profiles/{profile_id}/configs"
        headers = {"Authorization": f"Bearer {hmtoken}"}
        try:
            for cid in to_add:
                resp = requests.post(f"{base}/{cid}", headers=headers)
                resp.raise_for_status()
            for cid in to_remove:
                resp = requests.delete(f"{base}/{cid}", headers=headers)
                resp.raise_for_status()
            return True
        except Exception as e:
            logging.getLogger().error(f"Error setting configs for profile {profile_id}: {e}")
            return False