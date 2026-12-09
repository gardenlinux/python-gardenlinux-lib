# -*- coding: utf-8 -*-

"""
OCI image manifest
"""

from hashlib import sha256
from json import dumps as json_dumps
from os import PathLike
from pathlib import Path
from typing import Any, Dict

from oras.defaults import default_manifest_media_type as IMAGE_MANIFEST_MEDIA_TYPE
from oras.defaults import unknown_config_media_type as UNKNOWN_CONFIG_MEDIA_TYPE

from ..constants import (
    GL_DISTRIBUTION_NAME,
    GL_RELEASE_ID,
    GL_REPOSITORY_URL,
    GL_VENDOR_NAME,
)
from ..features import ArtifactBaseName, Flavor
from .layer import Layer
from .manifest import Manifest


class ImageManifest(Manifest):
    """
    OCI image manifest

    :author:     Garden Linux Maintainers
    :copyright:  Copyright 2024 SAP SE
    :package:    gardenlinux
    :subpackage: oci
    :since:      0.10.0
    :license:    https://www.apache.org/licenses/LICENSE-2.0
                 Apache License, Version 2.0
    """

    ANNOTATION_ARCH_KEY = "org.opencontainers.image.architecture"
    """
    OCI image manifest architecture annotation
    """
    ANNOTATION_ARTIFACT_BASE_NAME_KEY = "io.gardenlinux.image.artifact-base-name"
    """
    OCI image manifest Garden Linux artifact base name annotation
    """
    ANNOTATION_CNAME_KEY = "io.gardenlinux.image.cname"
    """
    OCI image manifest Garden Linux canonical name annotation
    """
    ANNOTATION_CNAME_DEPRECATED_KEY = "cname"
    """
    OCI image manifest Garden Linux canonical name deprecated annotation
    """
    ANNOTATION_COMMIT_KEY = "org.opencontainers.image.revision"
    """
    OCI image manifest commit hash annotation
    """
    ANNOTATION_FEATURE_SET_KEY = "io.gardenlinux.image.feature-set"
    """
    OCI image manifest Garden Linux feature set annotation
    """
    ANNOTATION_FEATURE_SET_DEPRECATED_KEY = "feature_set"
    """
    OCI image manifest Garden Linux feature set deprecated annotation
    """
    ANNOTATION_OS_ID_KEY = "io.gardenlinux.image.os-id"
    """
    OCI image manifest Garden Linux operating system annotation
    """
    ANNOTATION_SOURCE_REPO_KEY = "org.opencontainers.image.source"
    """
    OCI image manifest source repository URL annotation
    """
    ANNOTATION_VENDOR_KEY = "org.opencontainers.image.vendor"
    """
    OCI image manifest vendor annotation
    """
    ANNOTATION_VERSION_KEY = "org.opencontainers.image.version"
    """
    OCI image manifest version annotation
    """
    EMPTY_DESCRIPTOR_MEDIA_TYPE = "application/vnd.oci.empty.v1+json"
    """
    OCI empty descriptor media type
    """
    IMAGE_MANIFEST_MEDIA_TYPE = IMAGE_MANIFEST_MEDIA_TYPE
    """
    OCI image manifest media type
    """

    def __init__(self, *args: Any, **kwargs: Any):
        """
        Constructor __init__(Manifest)

        :since: 0.7.0
        """

        Manifest.__init__(self, *args, **kwargs)

        self._config_bytes = b"{}"

        if "config" not in self:
            self["config"] = {}

        if "layers" not in self:
            self["layers"] = []

    @property
    def arch(self) -> str:
        """
        Returns the architecture of the OCI image manifest.

        :return: (str) OCI image architecture
        :since:  0.7.0
        """

        if ImageManifest.ANNOTATION_ARCH_KEY not in self.get("annotations", {}):
            raise RuntimeError(
                f"Unexpected manifest with missing config annotation '{ImageManifest.ANNOTATION_ARCH_KEY}' found"
            )

        return self["annotations"][ImageManifest.ANNOTATION_ARCH_KEY]  # type: ignore[no-any-return]

    @arch.setter
    def arch(self, value: str) -> None:
        """
        Sets the architecture of the OCI image manifest.

        :param value: OCI image architecture

        :since: 0.7.0
        """

        self._ensure_annotations_dict()
        self["annotations"][ImageManifest.ANNOTATION_ARCH_KEY] = value

    @property
    def artifact_base_name(self) -> str:
        """
        Returns the Garden Linux artifact base name of the OCI image manifest.

        :return: (str) OCI image Garden Linux artifact base name
        :since:  1.0.0
        """

        if ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY in self.get(
            "annotations", {}
        ):
            return self["annotations"][ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY]  # type: ignore[no-any-return]

        return f"{self.cname}-{self.arch}-{self.version}-{self.commit_id}"

    @artifact_base_name.setter
    def artifact_base_name(self, value: str) -> None:
        """
        Sets the Garden Linux artifact base name of the OCI image manifest.

        :param value: OCI image Garden Linux artifact base name

        :since: 1.0.0
        """

        abn_object = ArtifactBaseName(value)

        self.cname = abn_object.cname
        self.arch = abn_object.arch
        self.version = abn_object.version
        # Reuse the whole commit hash if available, otherwise fall back to the commit ID
        self.commit = (
            abn_object.commit_hash if abn_object.commit_hash else abn_object.commit_id
        )

    @property
    def cname(self) -> str:
        """
        Returns the Garden Linux canonical name of the OCI image manifest.

        :return: (str) OCI image Garden Linux canonical name
        :since:  0.7.0
        """

        if ImageManifest.ANNOTATION_CNAME_KEY not in self.get("annotations", {}):
            raise RuntimeError(
                f"Unexpected manifest with missing config annotation '{ImageManifest.ANNOTATION_CNAME_KEY}' found"
            )

        return self["annotations"][ImageManifest.ANNOTATION_CNAME_KEY]  # type: ignore[no-any-return]

    @cname.setter
    def cname(self, value: str) -> None:
        """
        Sets the Garden Linux canonical name of the OCI image manifest.

        :param value: OCI image Garden Linux canonical name

        :since: 0.7.0
        """

        self._ensure_annotations_dict()
        self["annotations"][ImageManifest.ANNOTATION_CNAME_KEY] = value

    @property
    def config_json(self) -> bytes:
        """
        Returns the OCI image manifest config.

        :return: (bytes) OCI image manifest config
        :since:  0.7.0
        """

        return self._config_bytes

    @property
    def feature_set(self) -> str:
        """
        Returns the Garden Linux feature set of the OCI image manifest.

        :return: (str) OCI image Garden Linux feature set
        :since:  0.7.0
        """

        if ImageManifest.ANNOTATION_FEATURE_SET_KEY not in self.get("annotations", {}):
            raise RuntimeError(
                f"Unexpected manifest with missing config annotation '{ImageManifest.ANNOTATION_FEATURE_SET_KEY}' found"
            )

        return self["annotations"][ImageManifest.ANNOTATION_FEATURE_SET_KEY]  # type: ignore[no-any-return]

    @feature_set.setter
    def feature_set(self, value: str) -> None:
        """
        Sets the Garden Linux feature set of the OCI image manifest.

        :param value: OCI image Garden Linux feature set

        :since: 0.7.0
        """

        self._ensure_annotations_dict()
        self["annotations"][ImageManifest.ANNOTATION_FEATURE_SET_KEY] = value

    @property
    def flavor(self) -> str:
        """
        Returns the Garden Linux flavor of the OCI image manifest.

        :return: (str) OCI image Garden Linux flavor
        :since:  0.7.0
        """

        return Flavor(self.cname, self.arch).flavor

    @flavor.setter
    def flavor(self, value: str) -> None:
        """
        Sets the Garden Linux flavor of the OCI image manifest.

        :param value: OCI image Garden Linux flavor

        :since: 1.0.0
        """

        self._ensure_annotations_dict()

        if "-" not in value:
            raise RuntimeError(f"Garden Linux flavor is invalid: {value}")

        cname, arch = value.rsplit("-", 1)
        self["annotations"][ImageManifest.ANNOTATION_ARCH_KEY] = arch
        self["annotations"][ImageManifest.ANNOTATION_CNAME_KEY] = cname

    @property
    def extended_dict(self) -> Dict[str, Any]:
        """
        Returns the final parsed and extended OCI manifest dictionary

        :return: (dict) OCI manifest dictionary
        :since:  1.0.0
        """

        manifest_dict: Dict[str, Any] = Manifest.extended_dict.fget(self)  # type: ignore[attr-defined]
        manifest_annotations = manifest_dict["annotations"]

        if ImageManifest.ANNOTATION_TITLE_KEY not in manifest_annotations:
            manifest_annotations[ImageManifest.ANNOTATION_TITLE_KEY] = (
                GL_DISTRIBUTION_NAME
            )

        manifest_description = manifest_annotations[ImageManifest.ANNOTATION_TITLE_KEY]

        annotation_arch_key = ImageManifest.ANNOTATION_ARCH_KEY
        annotation_commit_key = ImageManifest.ANNOTATION_COMMIT_KEY
        annotation_version_key = ImageManifest.ANNOTATION_VERSION_KEY

        if annotation_arch_key in manifest_annotations:
            manifest_description += f" ({self.arch})"

        if ImageManifest.ANNOTATION_SOURCE_REPO_KEY not in manifest_annotations:
            manifest_annotations[ImageManifest.ANNOTATION_SOURCE_REPO_KEY] = (
                GL_REPOSITORY_URL
            )

        if annotation_version_key in manifest_annotations:
            manifest_annotations[Manifest.ANNOTATION_VERSION_DEPRECATED_KEY] = (
                self.version
            )
            manifest_description += " " + self.version

        if annotation_commit_key in manifest_annotations:
            manifest_annotations[Manifest.ANNOTATION_COMMIT_DEPRECATED_KEY] = (
                self.commit
            )
            manifest_description += f" ({self.commit_id})"

        if (
            ImageManifest.ANNOTATION_CNAME_KEY in manifest_annotations
            and annotation_arch_key in manifest_annotations
            and annotation_version_key in manifest_annotations
            and annotation_commit_key in manifest_annotations
        ):
            manifest_annotations[ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY] = (
                self.artifact_base_name
            )

            manifest_annotations[ImageManifest.ANNOTATION_CNAME_DEPRECATED_KEY] = (
                self.artifact_base_name
            )

            if ImageManifest.ANNOTATION_OS_ID_KEY not in manifest_annotations:
                manifest_annotations[ImageManifest.ANNOTATION_OS_ID_KEY] = GL_RELEASE_ID

            annotation_vendor_key = ImageManifest.ANNOTATION_VENDOR_KEY

            if annotation_vendor_key not in manifest_annotations:
                manifest_annotations[annotation_vendor_key] = GL_VENDOR_NAME

        if ImageManifest.ANNOTATION_FEATURE_SET_KEY in manifest_annotations:
            manifest_description += (
                " - " + manifest_annotations[ImageManifest.ANNOTATION_FEATURE_SET_KEY]
            )

        if ImageManifest.ANNOTATION_DESCRIPTION_KEY not in manifest_annotations:
            manifest_annotations[ImageManifest.ANNOTATION_DESCRIPTION_KEY] = (
                manifest_description
            )

        if annotation_arch_key in manifest_annotations:
            # @TODO: Deprectated annotation
            manifest_annotations["architecture"] = self.arch

        if ImageManifest.ANNOTATION_FEATURE_SET_KEY in manifest_annotations:
            manifest_annotations[
                ImageManifest.ANNOTATION_FEATURE_SET_DEPRECATED_KEY
            ] = manifest_annotations[ImageManifest.ANNOTATION_FEATURE_SET_KEY]

        return manifest_dict

    @property
    def layers_as_dict(self) -> Dict[str, Any]:
        """
        Returns the OCI image manifest layers as a dictionary.

        :return: (dict) OCI image manifest layers with title as key
        :since:  0.7.0
        """

        layers = {}

        for layer in self["layers"]:
            if ImageManifest.ANNOTATION_TITLE_KEY not in layer.get("annotations", {}):
                raise RuntimeError(
                    f"Unexpected layer with missing annotation '{ImageManifest.ANNOTATION_TITLE_KEY}' found"
                )

            layers[layer["annotations"][ImageManifest.ANNOTATION_TITLE_KEY]] = layer

        return layers

    def add_layer(self, layer: Layer | Dict[str, Any]) -> None:
        """
        Appends the given OCI image manifest layer to the manifest

        :param layer: OCI image manifest layer

        :since: 0.7.0
        """

        if isinstance(layer, Layer):
            layer_dict = layer.dict
        else:
            layer_dict = layer

        if ImageManifest.ANNOTATION_TITLE_KEY not in layer_dict.get("annotations", {}):
            raise RuntimeError(
                f"Unexpected layer with missing annotation '{ImageManifest.ANNOTATION_TITLE_KEY}' found"
            )

        image_title = layer_dict["annotations"][ImageManifest.ANNOTATION_TITLE_KEY]
        existing_layer_index = 0
        sorted_layer_keys: Dict[str | int, int] = {image_title: -1}

        for existing_layer in self["layers"]:
            existing_title = existing_layer["annotations"].get(
                ImageManifest.ANNOTATION_TITLE_KEY
            )

            if not existing_title:
                sorted_layer_keys[existing_layer_index] = existing_layer_index

            if image_title != existing_title:
                sorted_layer_keys[existing_title] = existing_layer_index

            existing_layer_index += 1

        layers_sorted = []

        for key in sorted(sorted_layer_keys):
            if sorted_layer_keys[key] >= 0:
                layers_sorted.append(self["layers"][sorted_layer_keys[key]])
            else:
                layers_sorted.append(layer_dict)

        self["layers"] = layers_sorted

    def config_from_dict(
        self, config: Dict[str, Any], annotations: Dict[str, Any]
    ) -> None:
        """
        Write a new OCI configuration to file, and generate oci metadata for it.

        For reference see https://github.com/opencontainers/image-spec/blob/main/config.md
        annotations, mediatype, size, digest are not part of digest and size calculation,
        and therefore must be attached to the output dict and not written to the file.

        :param config: dict with custom configuration (the payload of the configuration)
        :param annotations: dict with custom annotations to be attached to metadata part of config

        :since: 0.7.0
        """

        self._config_bytes = json_dumps(config).encode("utf-8")

        config["annotations"] = annotations

        config["mediaType"] = (
            UNKNOWN_CONFIG_MEDIA_TYPE
            if config
            else ImageManifest.EMPTY_DESCRIPTOR_MEDIA_TYPE
        )

        config["size"] = len(self._config_bytes)
        config["digest"] = f"sha256:{sha256(self._config_bytes).hexdigest()}"

        self["config"] = config

    def write_metadata_file(self, manifest_file_path_name: PathLike[str] | str) -> None:
        """
        Create OCI image manifest metadata and write it to the file given.

        :param manifest_file_path_name: OCI image manifest metadata file

        :since: 0.7.0
        """

        if not isinstance(manifest_file_path_name, PathLike):
            manifest_file_path_name = Path(manifest_file_path_name)

        # The manifest file must contain the whole OCI image manifest, otherwise digest calculation will fail
        with open(manifest_file_path_name, "wb") as fp:
            fp.write(self.json)

    @staticmethod
    def from_bytes(data: bytes) -> "ImageManifest":
        """
        Returns an OCI manifest instance for the bytes given.

        :return: (object) OCI manifest instance
        :since:  1.1.0
        """

        manifest = Manifest.from_bytes(data)

        if manifest.get("mediaType") != IMAGE_MANIFEST_MEDIA_TYPE:
            raise ValueError("OCI manifest given is not an image manifest")

        return ImageManifest(**manifest)

    @staticmethod
    def get_tag_for_image_manifest(manifest: "ImageManifest") -> str:
        """
        Returns a tag for the given OCI image manifest.

        :param manifest: OCI image manifest

        :since: 1.1.0
        """

        return f"{manifest.version}-{manifest.flavor}-{manifest.version}-{manifest.commit}-{manifest.arch}"

    @staticmethod
    def get_tag_for_image_manifest_values(
        cname: str, architecture: str, version: str, commit: str
    ) -> str:
        """
        Returns an OCI image manifest tag for the given values.

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The commit hash of the manifest

        :since: 1.1.0
        """

        return f"{version}-{cname}-{architecture}-{version}-{commit}-{architecture}"
