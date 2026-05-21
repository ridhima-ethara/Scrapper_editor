"""
Backend API Tests for AI Video Curation Platform
Tests: Auth endpoints, Admin endpoints, RBAC
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestHealthAndRoot:
    """Health check and root endpoint tests"""
    
    def test_health_endpoint(self):
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health endpoint working")
    
    def test_root_endpoint(self):
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200
        data = response.json()
        assert "AI Video Curation Platform API" in data["message"]
        print("✓ Root endpoint working")


class TestAuthEndpoints:
    """Authentication endpoint tests"""
    
    def test_login_with_valid_admin_credentials(self):
        """Test admin login with correct credentials"""
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert data["email"] == "admin@ethara.ai"
        assert data["role"] == "admin"
        assert "_id" in data
        # Check cookies are set
        assert "access_token" in session.cookies or response.cookies.get("access_token")
        print("✓ Admin login successful")
        return session
    
    def test_login_with_invalid_credentials(self):
        """Test login with wrong password"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "WrongPassword123"
        })
        assert response.status_code == 401
        data = response.json()
        assert "Invalid email or password" in data["detail"]
        print("✓ Invalid credentials rejected correctly")
    
    def test_login_with_nonexistent_user(self):
        """Test login with non-existent email"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "nonexistent@ethara.ai",
            "password": "SomePassword123"
        })
        assert response.status_code == 401
        print("✓ Non-existent user rejected correctly")
    
    def test_register_with_non_ethara_email(self):
        """Test registration with non @ethara.ai email fails"""
        response = requests.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Test User",
            "email": "test@gmail.com",
            "password": "Test@123"
        })
        assert response.status_code == 400
        data = response.json()
        assert "@ethara.ai" in data["detail"]
        print("✓ Non @ethara.ai email rejected correctly")
    
    def test_register_with_ethara_email(self):
        """Test registration with @ethara.ai email works"""
        import uuid
        unique_email = f"test_{uuid.uuid4().hex[:8]}@ethara.ai"
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Test User",
            "email": unique_email,
            "password": "Test@123"
        })
        assert response.status_code == 200, f"Registration failed: {response.text}"
        data = response.json()
        assert data["email"] == unique_email.lower()
        assert data["role"] == "pending"  # New users get pending role
        print(f"✓ Registration with {unique_email} successful")
        return data
    
    def test_auth_me_without_token(self):
        """Test /auth/me without authentication"""
        response = requests.get(f"{BASE_URL}/api/auth/me")
        assert response.status_code == 401
        print("✓ /auth/me correctly requires authentication")
    
    def test_auth_me_with_valid_session(self):
        """Test /auth/me with valid session"""
        session = requests.Session()
        # Login first
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert login_resp.status_code == 200
        
        # Now check /auth/me
        me_resp = session.get(f"{BASE_URL}/api/auth/me")
        assert me_resp.status_code == 200
        data = me_resp.json()
        assert data["email"] == "admin@ethara.ai"
        assert data["role"] == "admin"
        print("✓ /auth/me returns correct user data")
    
    def test_logout(self):
        """Test logout clears session"""
        session = requests.Session()
        # Login
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        
        # Logout
        logout_resp = session.post(f"{BASE_URL}/api/auth/logout")
        assert logout_resp.status_code == 200
        
        # Verify session is cleared
        me_resp = session.get(f"{BASE_URL}/api/auth/me")
        assert me_resp.status_code == 401
        print("✓ Logout works correctly")


class TestAdminEndpoints:
    """Admin-only endpoint tests"""
    
    @pytest.fixture
    def admin_session(self):
        """Get authenticated admin session"""
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200, f"Admin login failed: {response.text}"
        return session
    
    def test_admin_metrics_endpoint(self, admin_session):
        """Test /admin/metrics returns correct structure"""
        response = admin_session.get(f"{BASE_URL}/api/admin/metrics")
        assert response.status_code == 200, f"Metrics failed: {response.text}"
        data = response.json()
        
        # Verify structure
        assert "user_metrics" in data
        assert "dataset_metrics" in data
        assert "productivity" in data
        
        # Verify user_metrics structure
        um = data["user_metrics"]
        assert "total" in um
        assert "active" in um
        assert "role_distribution" in um
        assert isinstance(um["role_distribution"], dict)
        
        # Verify dataset_metrics structure
        dm = data["dataset_metrics"]
        assert "total_videos" in dm
        assert "approved" in dm
        assert "rejected" in dm
        
        # Verify productivity structure
        pm = data["productivity"]
        assert "total_tasks" in pm
        assert "completed" in pm
        assert "pending" in pm
        
        print(f"✓ Admin metrics: {um['total']} users, {dm['total_videos']} videos, {pm['total_tasks']} tasks")
    
    def test_admin_users_endpoint(self, admin_session):
        """Test /admin/users returns user list"""
        response = admin_session.get(f"{BASE_URL}/api/admin/users")
        assert response.status_code == 200, f"Users list failed: {response.text}"
        data = response.json()
        
        assert isinstance(data, list)
        assert len(data) >= 1  # At least admin user
        
        # Find admin user
        admin_user = next((u for u in data if u["email"] == "admin@ethara.ai"), None)
        assert admin_user is not None
        assert admin_user["role"] == "admin"
        assert "password_hash" not in admin_user  # Should not expose password
        print(f"✓ Admin users endpoint: {len(data)} users found")
    
    def test_admin_metrics_without_auth(self):
        """Test /admin/metrics requires authentication"""
        response = requests.get(f"{BASE_URL}/api/admin/metrics")
        assert response.status_code == 401
        print("✓ Admin metrics correctly requires authentication")
    
    def test_admin_users_without_auth(self):
        """Test /admin/users requires authentication"""
        response = requests.get(f"{BASE_URL}/api/admin/users")
        assert response.status_code == 401
        print("✓ Admin users correctly requires authentication")


class TestRoleBasedAccess:
    """Test RBAC - Role-based access control"""
    
    def test_pending_user_cannot_access_admin(self):
        """Test that pending users cannot access admin endpoints"""
        import uuid
        session = requests.Session()
        
        # Register a new user (will have pending role)
        unique_email = f"test_pending_{uuid.uuid4().hex[:8]}@ethara.ai"
        reg_resp = session.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Pending User",
            "email": unique_email,
            "password": "Test@123"
        })
        assert reg_resp.status_code == 200
        
        # Try to access admin endpoint
        metrics_resp = session.get(f"{BASE_URL}/api/admin/metrics")
        assert metrics_resp.status_code == 403  # Forbidden
        print("✓ Pending user correctly denied admin access")


class TestUserManagement:
    """Test user management operations"""
    
    @pytest.fixture
    def admin_session(self):
        session = requests.Session()
        session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        return session
    
    def test_update_user_role(self, admin_session):
        """Test admin can update user role"""
        import uuid
        
        # First create a test user
        unique_email = f"test_role_{uuid.uuid4().hex[:8]}@ethara.ai"
        reg_session = requests.Session()
        reg_resp = reg_session.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Role Test User",
            "email": unique_email,
            "password": "Test@123"
        })
        assert reg_resp.status_code == 200
        user_id = reg_resp.json()["_id"]
        
        # Update role to tasker
        update_resp = admin_session.put(f"{BASE_URL}/api/admin/users/{user_id}/role", json={
            "role": "tasker"
        })
        assert update_resp.status_code == 200, f"Role update failed: {update_resp.text}"
        
        # Verify role was updated
        users_resp = admin_session.get(f"{BASE_URL}/api/admin/users")
        users = users_resp.json()
        updated_user = next((u for u in users if u["_id"] == user_id), None)
        assert updated_user is not None
        assert updated_user["role"] == "tasker"
        print(f"✓ User role updated to tasker successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
