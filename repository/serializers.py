from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import ResearchPaper, CoAuthor, Dataset, Credential, can_access_visible_item

class SecureFileSerializerMixin:
    hidden_message = 'HIDDEN: Premium Reviewer Token Required'
    file_fields = []
    content_type = None

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        can_view = can_access_visible_item(
            user,
            instance.owner,
            getattr(instance, 'visibility', None),
            content_type=self.content_type or instance._meta.model_name,
        )

        profile = getattr(user, 'facultyprofile', None)
        is_owner = profile is not None and profile == getattr(instance, 'owner', None)
        is_reviewer = bool(profile and profile.is_reviewer)

        for field in self.file_fields:
            if field not in representation:
                continue

            if not can_view or not (user and (user.is_staff or is_owner or is_reviewer)):
                representation[field] = self.hidden_message
                continue
        return representation


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Custom JWT Serializer that injects the user's role claim ('reviewer' or 'basic')
    directly into the generated token payload.
    """
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        
        is_reviewer = False
        if hasattr(user, 'facultyprofile'):
            is_reviewer = user.facultyprofile.is_reviewer
            
        token['role'] = 'reviewer' if is_reviewer else 'basic'
        return token



class CoAuthorSerializer(serializers.ModelSerializer):
    """
    Serializes co-author information to build nested relations.
    """
    class Meta:
        model = CoAuthor
        fields = ['id', 'name', 'institution']
        extra_kwargs = {
            'id': {'read_only': False, 'required': False},
        }


class DatasetSerializer(SecureFileSerializerMixin, serializers.ModelSerializer):
    file_fields = ['data_file']
    content_type = 'dataset'

    class Meta:
        model = Dataset
        fields = ['id', 'owner', 'title', 'visibility', 'data_file', 'allow_download']
        read_only_fields = ['owner']


class CredentialSerializer(SecureFileSerializerMixin, serializers.ModelSerializer):
    file_fields = ['credential_file']
    content_type = 'credential'

    class Meta:
        model = Credential
        fields = ['id', 'owner', 'title', 'issuer', 'visibility', 'credential_file', 'issued_at', 'allow_download']
        read_only_fields = ['owner']


class ResearchPaperSerializer(SecureFileSerializerMixin, serializers.ModelSerializer):
    """
    Serializes academic research papers and handles automated 
    field-level data masking depending on token privileges.
    """
    file_fields = ['file', 'pdf_file']
    content_type = 'paper'

    co_authors = CoAuthorSerializer(many=True, required=False)
    pdf_file = serializers.SerializerMethodField()

    class Meta:
        model = ResearchPaper
        fields = ['id', 'owner', 'title', 'abstract', 'visibility', 'file', 'pdf_file', 'created_at', 'co_authors', 'allow_download']
        read_only_fields = ['owner']

    def get_pdf_file(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not obj.file:
            return None

        if not can_access_visible_item(user, obj.owner, obj.visibility, content_type='paper'):
            return None

        profile = getattr(user, 'facultyprofile', None)
        is_owner = profile is not None and profile == getattr(obj, 'owner', None)
        is_reviewer = bool(profile and profile.is_reviewer)

        if not (user and (user.is_staff or is_owner or is_reviewer)):
            return None

        try:
            return obj.file.url
        except Exception:
            return obj.file.name

    def create(self, validated_data):
        coauthors_data = validated_data.pop('co_authors', [])
        instance = ResearchPaper.objects.create(**validated_data)
        instance.replace_coauthors(coauthors_data)
        return instance

    def update(self, instance, validated_data):
        coauthors_data = validated_data.pop('co_authors', None)
        instance = super().update(instance, validated_data)

        if coauthors_data is not None:
            instance.replace_coauthors(coauthors_data)

        return instance
