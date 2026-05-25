"""
Backend API Tests for Video Discovery and Categories
Tests: Categories API, Video Discovery, Candidate Videos
"""
import pytest
import requests
import os
import time

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestCategoriesAPI:
    """Test categories endpoint returns the seeded category catalogue"""
    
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
    
    def test_categories_returns_list(self, admin_session):
        """Test /videos/categories returns a list of categories"""
        response = admin_session.get(f"{BASE_URL}/api/videos/categories")
        assert response.status_code == 200, f"Categories failed: {response.text}"
        data = response.json()
        
        assert isinstance(data, list), "Categories should return a list"
        assert len(data) >= 50, f"Expected at least 50 categories, got {len(data)}"
        print(f"✓ Categories endpoint returns {len(data)} categories")
    
    def test_categories_structure(self, admin_session):
        """Test each category has required fields"""
        response = admin_session.get(f"{BASE_URL}/api/videos/categories")
        assert response.status_code == 200
        data = response.json()
        
        for cat in data[:5]:  # Check first 5
            assert "category" in cat, "Category should have 'category' field"
            assert "subcategory" in cat, "Category should have 'subcategory' field"
            assert "description" in cat, "Category should have 'description' field"
        print("✓ Categories have correct structure (category, subcategory, description)")
    
    def test_categories_contains_expected_values(self, admin_session):
        """Test categories contain expected main categories"""
        response = admin_session.get(f"{BASE_URL}/api/videos/categories")
        assert response.status_code == 200
        data = response.json()
        
        # Get unique category names
        category_names = set(c["category"] for c in data)
        
        expected_categories = [
            "AV_SYNC_SOUND_EFFECTS",
            "MULTI_SPEAKER_DIALOGUE",
            "HIGH_MOTION_ACTION",
            "PERSON_EMOTING",
            "CINEMATIC_EMOTION_CLIPS",
            "IMMERSIVE_SPORTS_CLIPS",
        ]
        
        for expected in expected_categories:
            assert expected in category_names, f"Missing expected category: {expected}"
        print(f"✓ All expected main categories present: {expected_categories}")
    
    def test_categories_subcategories_count(self, admin_session):
        """Test subcategories are properly distributed"""
        response = admin_session.get(f"{BASE_URL}/api/videos/categories")
        assert response.status_code == 200
        data = response.json()
        
        # Count subcategories per main category
        from collections import Counter
        cat_counts = Counter(c["category"] for c in data)
        
        # Verify we have the expected seeded total
        total = sum(cat_counts.values())
        assert total == 50, f"Expected 50 total categories, got {total}"

        # Verify each main category has subcategories
        assert cat_counts.get("AV_SYNC_SOUND_EFFECTS", 0) == 8, f"AV_SYNC_SOUND_EFFECTS should have 8 subcategories"
        assert cat_counts.get("MULTI_SPEAKER_DIALOGUE", 0) == 11, f"MULTI_SPEAKER_DIALOGUE should have 11 subcategories"
        assert cat_counts.get("HIGH_MOTION_ACTION", 0) == 13, f"HIGH_MOTION_ACTION should have 13 subcategories"
        assert cat_counts.get("PERSON_EMOTING", 0) == 6, f"PERSON_EMOTING should have 6 subcategories"
        assert cat_counts.get("CINEMATIC_EMOTION_CLIPS", 0) == 6, f"CINEMATIC_EMOTION_CLIPS should have 6 subcategories"
        assert cat_counts.get("IMMERSIVE_SPORTS_CLIPS", 0) == 6, f"IMMERSIVE_SPORTS_CLIPS should have 6 subcategories"
        
        print(f"✓ Subcategory counts correct: {dict(cat_counts)}")


class TestCandidateVideos:
    """Test candidate videos endpoint"""
    
    @pytest.fixture
    def admin_session(self):
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200
        return session
    
    def test_candidates_endpoint_returns_videos(self, admin_session):
        """Test /videos/candidates returns discovered videos"""
        response = admin_session.get(f"{BASE_URL}/api/videos/candidates?limit=10")
        assert response.status_code == 200, f"Candidates failed: {response.text}"
        data = response.json()
        
        assert "videos" in data, "Response should have 'videos' key"
        assert "total" in data, "Response should have 'total' key"
        assert "page" in data, "Response should have 'page' key"
        assert "limit" in data, "Response should have 'limit' key"
        
        print(f"✓ Candidates endpoint: {data['total']} total videos, showing {len(data['videos'])}")
    
    def test_candidates_video_structure(self, admin_session):
        """Test candidate videos have required fields"""
        response = admin_session.get(f"{BASE_URL}/api/videos/candidates?limit=5")
        assert response.status_code == 200
        data = response.json()
        
        if data["videos"]:
            video = data["videos"][0]
            required_fields = ["video_id", "youtube_url", "title", "category", "subcategory", "status"]
            for field in required_fields:
                assert field in video, f"Video missing required field: {field}"
            print(f"✓ Video structure correct. Sample: {video['title'][:50]}...")
        else:
            print("⚠ No videos in database yet")
    
    def test_candidates_filter_by_status(self, admin_session):
        """Test filtering candidates by status"""
        response = admin_session.get(f"{BASE_URL}/api/videos/candidates?status=NEW&limit=5")
        assert response.status_code == 200
        data = response.json()
        
        for video in data["videos"]:
            assert video["status"] == "NEW", f"Expected status NEW, got {video['status']}"
        print(f"✓ Status filter works: {len(data['videos'])} NEW videos")
    
    def test_candidates_filter_by_category(self, admin_session):
        """Test filtering candidates by category"""
        response = admin_session.get(f"{BASE_URL}/api/videos/candidates?category=HIGH_MOTION_ACTION&limit=5")
        assert response.status_code == 200
        data = response.json()
        
        for video in data["videos"]:
            assert video["category"] == "HIGH_MOTION_ACTION", f"Expected HIGH_MOTION_ACTION, got {video['category']}"
        print(f"✓ Category filter works: {len(data['videos'])} HIGH_MOTION_ACTION videos")


class TestVideoDiscovery:
    """Test video discovery endpoint - yt-dlp integration"""
    
    @pytest.fixture
    def admin_session(self):
        session = requests.Session()
        response = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        assert response.status_code == 200
        return session
    
    def test_discovery_endpoint_works(self, admin_session):
        """Test /videos/discover endpoint returns results"""
        # Use a small max_results to speed up test
        payload = {
            "category": "HIGH_MOTION_ACTION",
            "subcategory": "Martial Arts & Fighting",
            "description": "Kung fu, boxing, wrestling, martial arts sparring",
            "max_results": 5
        }
        
        print("Starting video discovery (this may take 30-60 seconds)...")
        start_time = time.time()
        
        response = admin_session.post(f"{BASE_URL}/api/videos/discover", json=payload, timeout=120)
        
        elapsed = time.time() - start_time
        print(f"Discovery completed in {elapsed:.1f} seconds")
        
        assert response.status_code == 200, f"Discovery failed: {response.text}"
        data = response.json()
        
        assert "discovered_count" in data, "Response should have 'discovered_count'"
        assert "queries_used" in data, "Response should have 'queries_used'"
        
        print(f"✓ Discovery returned {data['discovered_count']} new videos")
        print(f"  Queries used: {data['queries_used'][:3]}...")
        
        # Verify videos were actually stored
        candidates_resp = admin_session.get(f"{BASE_URL}/api/videos/candidates?category=HIGH_MOTION_ACTION&limit=5")
        assert candidates_resp.status_code == 200
        candidates_data = candidates_resp.json()
        assert candidates_data["total"] > 0, "Should have videos in database after discovery"
        print(f"✓ Verified {candidates_data['total']} videos in database for HIGH_MOTION_ACTION")
    
    def test_discovery_requires_admin(self):
        """Test discovery endpoint requires admin role"""
        response = requests.post(f"{BASE_URL}/api/videos/discover", json={
            "category": "TEST",
            "subcategory": "TEST",
            "description": "TEST",
            "max_results": 5
        })
        assert response.status_code == 401, "Discovery should require authentication"
        print("✓ Discovery correctly requires authentication")


class TestTaskAssignment:
    """Test task assignment with categories"""
    
    @pytest.fixture
    def tasker_session(self):
        """Create a tasker user and return session"""
        import uuid
        session = requests.Session()
        
        # First login as admin to create tasker
        admin_session = requests.Session()
        admin_session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        
        # Register new user
        unique_email = f"test_tasker_{uuid.uuid4().hex[:8]}@ethara.ai"
        reg_resp = session.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Test Tasker",
            "email": unique_email,
            "password": "Test@123"
        })
        
        if reg_resp.status_code == 200:
            user_id = reg_resp.json()["_id"]
            # Update role to tasker
            admin_session.put(f"{BASE_URL}/api/admin/users/{user_id}/role", json={"role": "tasker"})
            # Re-login to get updated role
            session.post(f"{BASE_URL}/api/auth/login", json={
                "email": unique_email,
                "password": "Test@123"
            })
        
        return session
    
    def test_task_assignment_with_category(self, tasker_session):
        """Test assigning a task with category/subcategory"""
        # First check if there are any NEW videos
        admin_session = requests.Session()
        admin_session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@ethara.ai",
            "password": "Admin@123"
        })
        
        candidates = admin_session.get(f"{BASE_URL}/api/videos/candidates?status=NEW&category=HIGH_MOTION_ACTION&limit=1")
        candidates_data = candidates.json()
        
        if candidates_data["total"] == 0:
            pytest.skip("No NEW videos available for task assignment")
        
        # Try to assign task
        response = tasker_session.post(f"{BASE_URL}/api/tasks/assign", json={
            "category": "HIGH_MOTION_ACTION",
            "subcategory": "Martial Arts & Fighting",
            "description": "Kung fu, boxing, wrestling"
        })
        
        if response.status_code == 404:
            print("⚠ No available videos for this category (may already be assigned)")
            return
        
        assert response.status_code == 200, f"Task assignment failed: {response.text}"
        data = response.json()
        
        assert "id" in data, "Task should have an ID"
        assert data["category"] == "HIGH_MOTION_ACTION"
        assert data["subcategory"] == "Martial Arts & Fighting"
        assert data["status"] == "IN_PROGRESS"
        
        print(f"✓ Task assigned successfully: {data['id']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
