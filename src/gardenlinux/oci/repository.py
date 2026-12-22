# -*- coding: utf-8 -*-

"""
OCI repository
"""

import json
import logging
from base64 import b64encode
from collections.abc import Sequence
from configparser import UNNAMED_SECTION, ConfigParser
from os import PathLike, fdopen, getenv
from pathlib import Path
from tarfile import TarFile
from tempfile import TemporaryDirectory, mkstemp
from time import sleep
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import jsonschema
from oras.container import Container as OrasContainer
from oras.defaults import default_manifest_media_type as OCI_IMAGE_MANIFEST_MEDIA_TYPE
from oras.layout import NewLayout
from oras.provider import Registry
from oras.utils import extract_targz, make_targz
from requests import HTTPError, Response

from ..constants import (
    GL_CONTAINER_REGISTRY_BASE_URL,
    GL_DISTRIBUTION_NAME,
    OCI_IMAGE_INDEX_MEDIA_TYPE,
    REQUESTS_TIMEOUTS,
)
from ..features import ArtifactBaseName
from ..logger import LoggerSetup
from .image_manifest import ImageManifest
from .index import Index
from .layer import Layer
from .manifest import Manifest
from .schemas import index as IndexSchema


class Repository(Registry):  # type: ignore[misc]
    """
    OCI repository instance to provide methods for interaction.

    :author:     Garden Linux Maintainers
    :copyright:  Copyright 2024 SAP SE
    :package:    gardenlinux
    :subpackage: oci
    :since:      1.0.0
    :license:    https://www.apache.org/licenses/LICENSE-2.0
                 Apache License, Version 2.0
    """

    def __init__(
        self,
        repository_url: str,
        insecure: bool = False,
        token: Optional[str] = None,
        logger: Optional[logging.Logger] = None,
    ):
        """
        Constructor __init__(Repository)

        :param repository_url: OCI repository URL
        :param insecure: True if access is provided via HTTP without encryption
        :param token: OCI access token
        :param logger: Logger instance

        :since: 1.0.0
        """

        repository_data = repository_url.rsplit(":", 1)

        if len(repository_data) < 2:
            raise RuntimeError("Repository name given is invalid")

        self._repository_tag = repository_data[1]

        if "://" in repository_data[0]:
            scheme = repository_data[0].split(":", 1)[0].lower()
            insecure = scheme != "https"

            self._repository_url = repository_data[0]
        else:
            scheme = "http" if insecure else "https"

            self._repository_url = f"{scheme}://{repository_data[0]}"

        repository_url_data = urlsplit(self._repository_url)
        self._token = None

        if token is None:
            token = getenv("GL_CLI_REGISTRY_TOKEN")

        if token is not None:
            auth_backend = "token"
            self._token = b64encode(token.encode("utf-8")).decode("utf-8")
        else:
            auth_backend = "basic"

        Registry.__init__(
            self,
            hostname=repository_url_data.netloc,
            auth_backend=auth_backend,
            insecure=insecure,
        )

        if logger is None or not logger.hasHandlers():
            logger = LoggerSetup.get_logger("gardenlinux.oci")

        self._repository_name = repository_url_data.path[1:]
        self._logger = logger

        if self._token is not None:
            self.auth.set_token_auth(self._token)
        else:
            # Authentication credentials from environment
            username = getenv("GL_CLI_REGISTRY_USERNAME")
            password = getenv("GL_CLI_REGISTRY_PASSWORD")

            # Login to registry if credentials are provided
            if username and password:
                self._logger.debug(
                    "gardenlinux.oci.Repository logging in with username/password"
                )

                try:
                    self.login(username, password)
                except Exception as login_error:
                    self._logger.error(f"Login error: {str(login_error)}")

    def _check_200_completed_response(self, response: Response) -> None:
        """
        Waits for a manifest response to be reported as completed.

        :param reference: OCI repository reference (tag)

        :since: 1.1.3
        """

        self._check_200_response(response)
        test_response = response

        for _ in range(0, 50 * REQUESTS_TIMEOUTS[1]):
            test_response = self.do_request(
                response.url,
                headers={
                    "Accept": f"{OCI_IMAGE_INDEX_MEDIA_TYPE}, {OCI_IMAGE_MANIFEST_MEDIA_TYPE}"
                },
            )

            if test_response.status_code in [200, 201, 202]:
                break

            sleep(0.2)

        self._check_200_response(test_response)

    def extend_image_manifest(
        self,
        manifest: ImageManifest,
        cname: str,
        architecture: str,
        version: str,
        commit: str,
        feature_set: str = "",
    ) -> ImageManifest:
        """
        Extend an OCI image manifest

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The commit hash of the manifest
        :param feature_set: The expanded list of the included features of this manifest

        :return: (object) OCI image manifest
        :since:  1.1.0
        """

        if not architecture:
            raise ValueError(
                "Failed to validate input for generating an OCI image manifest"
            )

        manifest.arch = architecture

        if cname:
            manifest.cname = cname

        if version:
            manifest.version = version

        if commit:
            manifest.commit = commit

        return manifest

    def generate_image_manifest(
        self,
        cname: str,
        architecture: str,
        version: str,
        commit: str,
        feature_set: str = "",
    ) -> ImageManifest:
        """
        Generates an OCI image manifest

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The commit hash of the manifest
        :param feature_set: The expanded list of the included features of this manifest

        :return: (object) OCI image manifest
        :since:  0.10.0
        """

        if not architecture or not version or not commit:
            raise ValueError(
                "Failed to validate input for generating an OCI image manifest"
            )

        abn_object = ArtifactBaseName(f"{cname}-{architecture}-{version}-{commit}")
        manifest = ImageManifest()

        manifest.flavor = abn_object.flavor
        manifest.feature_set = feature_set
        manifest.version = version
        manifest.commit = commit

        manifest.config_from_dict(
            {},
            {"cname": cname, "architecture": architecture},
        )

        return manifest

    def generate_index(self) -> Index:
        """
        Generates an OCI image index

        :return: (object) OCI image index
        :since:  0.7.0
        """

        index = Index()
        index[Manifest.ANNOTATION_DESCRIPTION_KEY] = (
            f"{GL_DISTRIBUTION_NAME} ({GL_CONTAINER_REGISTRY_BASE_URL})"
        )
        return index

    def generate_manifest(
        self,
        version: str = "",
        commit: str = "",
    ) -> Manifest:
        """
        Generates an OCI manifest

        :param version: Artifacts version of the manifest
        :param commit: The commit hash of the manifest

        :return: (object) OCI manifest
        :since:  0.9.2
        """

        manifest = Manifest()

        manifest.version = version
        manifest.commit = commit

        return manifest

    def get_image_manifest_object(
        self,
        reference: Optional[str] = "",
    ) -> ImageManifest:
        """
        Returns an OCI image manifest.

        :param reference: OCI repository reference (tag)

        :return: (object) OCI image manifest
        :since:  1.1.0
        """

        if not reference:
            reference = self._repository_tag

        registry_name = f"{self._repository_name}:{reference}"

        return ImageManifest(
            self.get_manifest(
                registry_name, allowed_media_type=[OCI_IMAGE_MANIFEST_MEDIA_TYPE]
            )
        )

    def _get_index_without_response_parsing(self) -> Response:
        """
        Return the response of an OCI image index request.

        :return: (object) OCI image index request response
        :since:  0.7.0
        """

        manifest_url = self.get_container(
            f"{self._repository_name}:{self._repository_tag}"
        ).manifest_url()

        return self.do_request(  # type: ignore[no-any-return]
            f"{self.prefix}://{manifest_url}",
            headers={"Accept": OCI_IMAGE_INDEX_MEDIA_TYPE},
        )

    def get_manifest_object(
        self,
        reference: Optional[str] = "",
    ) -> Manifest:
        """
        Returns an OCI manifest object (`gardenlinux.oci.Manifest`).

        :param reference: OCI repository reference (tag)

        :return: (object) OCI image manifest
        :since:  1.1.0
        """

        if not reference:
            reference = self._repository_tag

        registry_name = f"{self._repository_name}:{reference}"

        return Manifest(self.get_manifest(registry_name))

    def _get_manifest_without_response_parsing(self, reference: str) -> Response:
        """
        Return the response of an OCI image manifest request.

        :return: (object) OCI image manifest request response
        :since:  0.7.0
        """

        return self.do_request(  # type: ignore[no-any-return]
            f"{self.prefix}://{self.hostname}/v2/{self._repository_name}/manifests/{reference}",
            headers={"Accept": OCI_IMAGE_MANIFEST_MEDIA_TYPE},
        )

    def push_index(
        self, index: Index, tag: Optional[str] = None, validate: Optional[bool] = False
    ) -> None:
        """
        Pushs the given OCI index manifest.

        :param index:    OCI index manifest to push
        :param tag:      Tags to push the index for
        :param validate: Validate the pushed index to match the expected content

        :since: 1.0.0
        """

        index_kwargs = {}

        if tag is not None:
            index_kwargs["reference"] = tag

        self._check_200_completed_response(self._upload_index(index, **index_kwargs))

        if validate:
            reference = index_kwargs.get("reference", self._repository_tag)

            assert index.extended_dict == self.get_manifest(
                f"{self._repository_url}:{reference}",
                allowed_media_type=[OCI_IMAGE_INDEX_MEDIA_TYPE],
            ), "OCI index JSON data mismatch"

    def push_index_from_directory(
        self,
        manifests_dir: PathLike[str] | str,
        additional_tags: Optional[List[str]] = None,
        validate: Optional[bool] = False,
    ) -> None:
        """
        Pushs the an OCI index manifest based on the OCI image manifests in a given
        directory.

        :param manifests_dir:   Directory where the manifest entries are read from
        :param additional_tags: Additional tags to push the index with
        :param validate:        Validate the pushed index to match the expected content

        :since: 0.7.0
        """

        if not isinstance(manifests_dir, PathLike):
            manifests_dir = Path(manifests_dir)

        index = self.read_or_generate_index()

        # Ensure mediaType is set for existing indices
        if "mediaType" not in index:
            index["mediaType"] = OCI_IMAGE_INDEX_MEDIA_TYPE

        new_entries = 0

        for file_path_name in manifests_dir.iterdir():  # type: ignore[attr-defined]
            with open(file_path_name, "rb") as fp:
                manifest_data = fp.read()

                manifest = json.loads(manifest_data)
                manifest_digest = Manifest.get_digest_for_bytes(manifest_data)

            if (
                manifest["annotations"][ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY]
                in index.manifests_as_dict
            ):
                existing_manifest = index.manifests_as_dict[
                    manifest["annotations"][
                        ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY
                    ]
                ]

                if manifest_digest == existing_manifest["digest"]:
                    self._logger.debug(
                        f"gardenlinux.oci.Repository.push_index_from_directory(): Skipping manifest with digest {manifest_digest} - already exists"
                    )

                    continue

            index.add_manifest(manifest)

            self._logger.info(
                f"Index appended locally {manifest['annotations'][ImageManifest.ANNOTATION_ARTIFACT_BASE_NAME_KEY]}"
            )

            new_entries += 1

        self.push_index(index)

        if validate:
            assert index.extended_dict == self.get_manifest(
                f"{self._repository_url}:{self._repository_tag}",
                allowed_media_type=[OCI_IMAGE_INDEX_MEDIA_TYPE],
            ), "OCI index JSON data mismatch"

        self._logger.info(f"Index pushed with {new_entries} new entries")

        if isinstance(additional_tags, Sequence) and len(additional_tags) > 0:
            self._logger.info(f"Processing {len(additional_tags)} additional tags")

            self.push_index_for_tags(
                index,
                additional_tags,
            )

    def push_index_for_tags(
        self, index: Index, tags: List[str], validate: Optional[bool] = False
    ) -> None:
        """
        Push tags for an given OCI image index.

        :param index:    OCI image index
        :param tags:     List of tags to push the index for
        :param validate: Validate the pushed index to match the expected content

        :since: 0.7.0
        """

        # For each additional tag, push the index using Registry.upload_index
        for tag in tags:
            self.push_index(index, tag, validate)

    def push_manifest(
        self,
        manifest: Manifest,
        manifest_file: Optional[str] = None,
        additional_tags: Optional[List[str]] = None,
        validate: Optional[bool] = False,
    ) -> Manifest:
        """
        Pushes an OCI image manifest.

        :param manifest:                OCI image manifest
        :param artifacts_with_metadata: A list of file names and their artifacts metadata
        :param manifest_file:           File name where the modified manifest is written to
        :param additional_tags:         Additional tags to push the manifest with
        :param validate:                Validate the pushed manifest to match the expected content

        :return: (object) OCI image manifest
        :since:  0.7.0
        """

        if not isinstance(manifest, Manifest):
            raise RuntimeError("Artifacts image manifest given is invalid")

        if isinstance(manifest, ImageManifest):
            fd, config_file = mkstemp()

            try:
                with fdopen(fd, mode="wb") as fp:
                    fp.write(manifest.config_json)

                self._check_200_response(
                    self.upload_blob(
                        config_file,
                        f"{self._repository_name}:{self._repository_tag}",
                        manifest["config"],
                    )
                )

                self._logger.debug(
                    f"gardenlinux.oci.Repository.push_manifest(): Successfully pushed config for {self._repository_name}:{self._repository_tag}"
                )
            finally:
                Path(config_file).unlink()

        manifest_repository = OrasContainer(
            f"{self._repository_url}:{self._repository_tag}"
        )

        self._check_200_completed_response(
            self.upload_manifest(manifest, manifest_repository)
        )

        if validate:
            assert manifest.extended_dict == self.get_manifest_object(
                self._repository_tag
            ), "OCI image JSON data mismatch"

        self._logger.info(
            f"Successfully pushed {manifest_repository} ({manifest.digest})"
        )

        if isinstance(additional_tags, Sequence) and len(additional_tags) > 0:
            self._logger.info(f"Processing {len(additional_tags)} additional tags")

            self.push_manifest_for_tags(
                manifest,
                additional_tags,
            )

        if manifest_file is not None and isinstance(manifest, ImageManifest):
            manifest.write_metadata_file(manifest_file)
            self._logger.info(f"Index entry written to {manifest_file}")

        return manifest

    def push_manifest_and_artifacts(
        self,
        manifest: ImageManifest,
        artifacts_with_metadata: list[Dict[str, Any]],
        artifacts_dir: PathLike[str] | str = ".build",
        manifest_file: Optional[str] = None,
        additional_tags: Optional[List[str]] = None,
        validate: Optional[bool] = False,
    ) -> Manifest:
        """
        Pushes an OCI image manifest and its artifacts.

        :param manifest:                OCI image manifest
        :param artifacts_with_metadata: A list of file names and their artifacts metadata
        :param artifacts_dir:           Path of the image artifacts
        :param manifest_file:           File name where the modified manifest is written to
        :param additional_tags:         Additional tags to push the manifest with
        :param validate:                Validate the pushed manifest to match the expected content

        :return: (object) OCI image manifest
        :since:  0.7.0
        """

        if not isinstance(manifest, ImageManifest):
            raise RuntimeError("Artifacts image manifest given is invalid")

        if not isinstance(artifacts_dir, PathLike):
            artifacts_dir = Path(artifacts_dir)

        registry_name = f"{self._repository_name}:{self._repository_tag}"

        # For each file, create sign, attach and push a layer
        for artifact in artifacts_with_metadata:
            file_path_name = artifacts_dir.joinpath(artifact["file_name"])  # type: ignore[attr-defined]

            layer = Layer(file_path_name, artifact["media_type"])

            if artifact["annotations"]:
                layer["annotations"].update(artifact["annotations"])

            if not file_path_name.exists():
                raise ValueError(f"{file_path_name} does not exist.")

            cleanup_blob = False

            try:
                if file_path_name.is_dir():
                    file_path_name = Path(make_targz(file_path_name))
                    cleanup_blob = True

                manifest.add_layer(layer)
                layer_dict = layer.dict

                self._logger.debug(
                    f"gardenlinux.oci.Repository.push_manifest_and_artifacts(): {layer_dict}"
                )

                self._check_200_response(
                    self.upload_blob(file_path_name, registry_name, layer_dict)
                )

                self._logger.info(
                    f"Pushed {artifact['file_name']}: {layer_dict['digest']}"
                )
            finally:
                if cleanup_blob and file_path_name.exists():
                    file_path_name.unlink()

        self.push_manifest(manifest, manifest_file, additional_tags, validate)

        return manifest

    def push_manifest_and_artifacts_from_directory(
        self,
        manifest: ImageManifest,
        artifacts_dir: PathLike[str] | str = ".build",
        manifest_file: Optional[str] = None,
        additional_tags: Optional[List[str]] = None,
        validate: Optional[bool] = False,
    ) -> Manifest:
        """
        Pushes an OCI image manifest and its artifacts from the given directory.

        :param manifest:        OCI image manifest
        :param artifacts_dir:   Path of the image artifacts
        :param manifest_file:   File name where the modified manifest is written to
        :param additional_tags: Additional tags to push the manifest with
        :param validate:        Validate the pushed manifest to match the expected content

        :return: (object) OCI image manifest
        :since:  0.7.0
        """

        if not isinstance(artifacts_dir, PathLike):
            artifacts_dir = Path(artifacts_dir)

        if not isinstance(manifest, ImageManifest):
            raise RuntimeError("Artifacts image manifest given is invalid")

        # Scan and extract nested artifacts
        for file_path_name in artifacts_dir.glob("*.pxe.tar.gz"):  # type: ignore[attr-defined]
            self._logger.info(f"Found nested artifact {file_path_name}")
            extract_targz(file_path_name, artifacts_dir)

        files = [
            file_name
            for file_name in artifacts_dir.iterdir()  # type: ignore[attr-defined]
            if file_name.is_file()
        ]

        artifacts_with_metadata = Repository.get_artifacts_metadata_from_files(
            files, manifest.arch
        )

        for artifact in artifacts_with_metadata:
            if artifact["media_type"] == "application/io.gardenlinux.release":
                artifact_config = ConfigParser(allow_unnamed_section=True)
                artifact_config.read(artifacts_dir.joinpath(artifact["file_name"]))  # type: ignore[attr-defined]

                if artifact_config.has_option(UNNAMED_SECTION, "GARDENLINUX_FEATURES"):
                    manifest.feature_set = artifact_config.get(
                        UNNAMED_SECTION, "GARDENLINUX_FEATURES"
                    )

                if manifest.commit == "" and artifact_config.has_option(
                    UNNAMED_SECTION, "GARDENLINUX_COMMIT_ID"
                ):
                    manifest.commit = artifact_config.get(
                        UNNAMED_SECTION, "GARDENLINUX_COMMIT_ID"
                    )

        return self.push_manifest_and_artifacts(
            manifest,
            artifacts_with_metadata,
            artifacts_dir,
            manifest_file,
            additional_tags,
            validate,
        )

    def push_manifest_for_tags(
        self, manifest: Manifest, tags: List[str], validate: Optional[bool] = False
    ) -> None:
        """
        Push tags for an given OCI image manifest.

        :param manifest: OCI image manifest
        :param tags:     List of tags to push the index for
        :param validate: Validate the pushed manifest to match the expected content

        :since: 0.7.0
        """

        # For each additional tag, push the manifest using Registry.upload_manifest
        for tag in tags:
            manifest_repository = OrasContainer(f"{self._repository_url}:{tag}")

            self._check_200_completed_response(
                self.upload_manifest(manifest, manifest_repository)
            )

            if validate:
                assert manifest.extended_dict == self.get_manifest_object(tag), (
                    "OCI manifest JSON data mismatch"
                )

    def push_oci_archive(
        self,
        oci_archive_file_name: str | PathLike[str],
        oci_image_ref_name: Optional[str] = None,
        additional_tags: Optional[List[str]] = None,
    ) -> None:
        """
        Pushes an OCI image archive.

        :param oci_archive_file_name: Path of the image artifacts
        :param oci_image_ref_name:    File name where the modified manifest is written to
        :param additional_tags:       Additional tags to push the manifest with

        :since: 1.0.0
        """

        if not isinstance(oci_archive_file_name, PathLike):
            oci_archive_file_name = Path(oci_archive_file_name)

        if not oci_image_ref_name:
            oci_image_ref_name = None

        registry_name = f"{self._repository_name}:{self._repository_tag}"

        with TemporaryDirectory() as tmpdir:
            tar_file = TarFile.taropen(oci_archive_file_name)
            tar_file.extractall(tmpdir)

            layout = NewLayout(tmpdir)
            layout.push_to_registry(self, registry_name, tag=oci_image_ref_name)

        self._logger.info(f"Successfully pushed {registry_name}")

        if isinstance(additional_tags, Sequence) and len(additional_tags) > 0:
            self._logger.info(f"Processing {len(additional_tags)} additional tags")

            self.push_manifest_for_tags(
                self.get_image_manifest_object(),
                additional_tags,
            )

    def read_index(self) -> Index:
        """
        Reads the OCI image index from registry.

        :return: (object) OCI image index
        :since:  1.0.0
        """

        response = self._get_index_without_response_parsing()

        if response.ok:
            index = Index(**response.json())
        else:
            response.raise_for_status()

        return index

    def read_index_bytes(self) -> bytes:
        """
        Reads the OCI image index raw bytes data from registry.

        :return: (bytes) OCI image index raw bytes data
        :since:  1.1.0
        """

        response = self._get_index_without_response_parsing()

        if not response.ok:
            response.raise_for_status()

        return response.content

    def read_manifest(
        self,
        cname: Optional[str] = None,
        architecture: str = "",
        version: str = "",
        commit: str = "",
    ) -> Manifest | ImageManifest:
        """
        Reads the OCI manifest from registry.

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The Git commit ID of the manifest

        :return: (object) OCI manifest
        :since:  1.0.0
        """

        if cname is None:
            manifest_type = Manifest
        else:
            manifest_type = ImageManifest

        response = self._read_manifest_response(cname, architecture, version, commit)

        if response.ok:
            response_data = response.json()

            if (
                response_data.get("mediaType")
                == ImageManifest.IMAGE_MANIFEST_MEDIA_TYPE
            ):
                manifest_type = ImageManifest

            manifest = manifest_type(**response_data)
        else:
            response.raise_for_status()

        return manifest

    def read_manifest_bytes(
        self,
        cname: Optional[str] = None,
        architecture: str = "",
        version: str = "",
        commit: str = "",
    ) -> bytes:
        """
        Reads the OCI manifest raw bytes data from registry.

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The Git commit ID of the manifest

        :return: (bytes) OCI manifest raw bytes data
        :since:  1.1.0
        """

        response = self._read_manifest_response(cname, architecture, version, commit)

        if not response.ok:
            response.raise_for_status()

        return response.content

    def _read_manifest_response(
        self,
        cname: Optional[str] = None,
        architecture: str = "",
        version: str = "",
        commit: str = "",
    ) -> Response:
        """
        Reads the OCI manifest response.

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The Git commit ID of the manifest

        :return: (object) OCI manifest response
        :since:  1.1.0
        """

        resource = self._repository_tag

        if cname is not None:
            abn_object = ArtifactBaseName(f"{cname}-{architecture}-{version}-{commit}")
            resource += f"-{abn_object}-{architecture}"

        return self._get_manifest_without_response_parsing(resource)

    def read_or_generate_index(self) -> Index:
        """
        Reads from registry or generates the OCI image index.

        :return: OCI image index
        :since:  0.7.0
        """

        try:
            index = self.read_index()
        except HTTPError as exc:
            if exc.response.status_code == 404:
                self._logger.debug(
                    f"gardenlinux.oci.Repository.read_index() failed: {exc}"
                )
            else:
                raise

            index = self.generate_index()

        return index

    def read_or_generate_manifest(
        self,
        cname: Optional[str] = None,
        architecture: str = "",
        version: str = "",
        commit: str = "",
        feature_set: str = "",
    ) -> Manifest | ImageManifest:
        """
        Reads from registry or generates the OCI manifest.

        :param cname: Canonical name of the manifest
        :param architecture: Target architecture of the manifest
        :param version: Artifacts version of the manifest
        :param commit: The Git commit ID of the manifest
        :param feature_set: The expanded list of the included features of this manifest

        :return: OCI image manifest
        :since:  0.7.0
        """

        manifest = None

        if cname:
            try:
                manifest = self.read_manifest(cname, architecture, version, commit)
            except HTTPError as exc:
                if exc.response.status_code == 404:
                    self._logger.debug(
                        f"gardenlinux.oci.Repository.read_manifest() failed: {exc}"
                    )
                else:
                    raise

            manifest = self.generate_image_manifest(
                cname, architecture, version, commit, feature_set
            )
        else:
            manifest = self.generate_manifest(version, commit)

        return manifest

    def _upload_index(self, index: Index, reference: Optional[str] = None) -> Response:
        """
        Uploads the given OCI image index and returns the response.

        :param index:     OCI image index
        :param reference: OCI repository reference (tag) to push to

        :return: (object) OCI image index put response
        :since:  0.7.0
        """

        jsonschema.validate(index, schema=IndexSchema)

        if reference is None:
            reference = self._repository_tag

        return self.do_request(  # type: ignore[no-any-return]
            f"{self.prefix}://{self.hostname}/v2/{self._repository_name}/manifests/{reference}",
            "PUT",
            headers={"Content-Type": OCI_IMAGE_INDEX_MEDIA_TYPE},
            json=index.extended_dict,
        )

    def upload_manifest(
        self, manifest: Manifest, repository: OrasContainer
    ) -> Response:
        """
        oras-project.github.io: Read a manifest file and upload it.

        :param manifest:   Manifest to upload
        :param repository: Repository URI

        :return: (object) OCI manifest put response
        :since:  1.0.0
        """

        return Registry.upload_manifest(self, manifest.extended_dict, repository)  # type: ignore[no-any-return]

    @staticmethod
    def get_artifacts_metadata_from_files(
        files: List[str], arch: str
    ) -> List[Dict[str, Any]]:
        """
        Returns OCI layer metadata for the given list of files.

        :param files: a list of filenames (not paths) to set oci_metadata for
        :param arch: arch of the target image

        :return: (list) List of dicts, where each dict represents a layer
        :since:  0.7.0
        """

        artifacts_with_metadata = []

        for file_name in files:
            artifacts_with_metadata.append(
                Layer.generate_metadata_from_file_name(file_name, arch)
            )

        return artifacts_with_metadata
