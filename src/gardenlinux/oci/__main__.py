#!/usr/bin/env python3

"""
gl-oci main entrypoint
"""

import argparse
import json
from os import getenv
from pathlib import Path
from typing import Optional

from .image_manifest import ImageManifest
from .podman import Podman
from .podman_context import PodmanContext
from .repository import Repository


def _add_additional_tag_list_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--additional-tag` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--additional-tag",
        action="append",
        default=[],
        dest="additional_tag",
        help="Additional tag to push",
    )


def _add_arch_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--arch` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--arch",
        required=False,
        dest="arch",
        help="Target image CPU architecture",
    )


def _add_build_arg_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--build-arg` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--build-arg",
        action="append",
        default=[],
        dest="build_arg",
        help="Additional build args for Containerfile",
    )


def _add_cname_to_parser(
    parser: argparse.ArgumentParser, required: bool = True
) -> None:
    """
    Add `--cname` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--cname",
        required=required,
        dest="cname",
        help="Garden Linux Canonical Name",
    )


def _add_commit_to_parser(
    parser: argparse.ArgumentParser, required: bool = True
) -> None:
    """
    Add `--commit` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--commit",
        required=required,
        dest="commit",
        help="Commit ID or hash",
    )


def _add_cosign_file_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--cosign-file` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--cosign-file",
        type=Path,
        required=False,
        dest="cosign_file",
        help="A file where pushed manifests digests is written to.",
    )


def _add_dir_to_parser(
    parser: argparse.ArgumentParser, help_text: str, default_value: Optional[str] = None
) -> None:
    """
    Add `--dir` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--dir",
        type=Path,
        required=(default_value is None),
        default=default_value,
        dest="directory",
        help=help_text,
    )


def _add_manifest_file_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--manifest-file` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--manifest-file",
        type=Path,
        default="oci_manifest.json",
        dest="manifest_file",
        help="A file where the metadata for the pushed manifest is written to.",
    )


def _add_oci_archive_to_parser(
    parser: argparse.ArgumentParser, required: bool = True
) -> None:
    """
    Add `--oci-archive` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--oci-archive",
        type=Path,
        required=required,
        dest="oci_archive",
        help="OCI archive path and file name",
    )


def _add_oci_destination_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--destination` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--destination",
        required=False,
        dest="destination",
        help="OCI repository destination",
    )


def _add_oci_image_ref_name_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--oci-image-ref-name` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--oci-image-ref-name",
        required=False,
        dest="oci_image_ref_name",
        default="",
        help="OCI image ref name",
    )


def _add_oci_index_args_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--index and --index-tag` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--index",
        required=True,
        dest="index",
        help="OCI image index",
    )

    parser.add_argument(
        "--index-tag",
        required=True,
        dest="index_tag",
        help="OCI image index tag",
    )


def _add_oci_insecure_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--insecure` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--insecure",
        action=argparse.BooleanOptionalAction,
        dest="insecure",
        default=False,
        help="Use HTTP to communicate with the registry",
    )


def _add_oci_platform_to_parser(
    parser: argparse.ArgumentParser, required: bool = True
) -> None:
    """
    Add `--platform` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--platform",
        required=required,
        dest="platform",
        help="OCI platform as os/arch/variant",
    )


def _add_oci_repository_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--repository` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--repository",
        required=True,
        dest="repository",
        help="Repository path",
    )


def _add_oci_tag_to_parser(
    parser: argparse.ArgumentParser,
    required: bool = True,
    multiple: bool = False,
) -> None:
    """
    Add `--tag` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    kwargs = {
        "required": required,
        "dest": "tag",
        "help": "OCI tag of image",
    }

    if multiple:
        kwargs["action"] = "append"
        kwargs["default"] = []

    parser.add_argument("--tag", **kwargs)  # type: ignore[arg-type]


def _add_validate_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--validate` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--validate",
        action=argparse.BooleanOptionalAction,
        dest="validate",
        default=True,
        help="Validate data",
    )


def _add_version_to_parser(parser: argparse.ArgumentParser) -> None:
    """
    Add `--version` to the given argument parser.

    :param parser: ArgumentParser instance

    :since: 1.0.0
    """

    parser.add_argument(
        "--version",
        required=False,
        dest="version",
        help="Version of image",
    )


def get_parser() -> argparse.ArgumentParser:
    """
    Get the argument parser for gl-oci.
    Used for documentation generation.

    :return: ArgumentParser instance
    :since: 1.0.0
    """

    parser = argparse.ArgumentParser(
        prog="gl-oci",
        description="gl-oci provides functionality to handle OCI images.",
    )

    subparsers = parser.add_subparsers(dest="action", help="Action to perform.")

    add_image_to_index_parser = subparsers.add_parser("add-image-to-index")

    _add_oci_index_args_to_parser(add_image_to_index_parser)
    _add_oci_repository_to_parser(add_image_to_index_parser)
    _add_oci_tag_to_parser(add_image_to_index_parser)
    _add_oci_platform_to_parser(add_image_to_index_parser, False)
    _add_oci_insecure_to_parser(add_image_to_index_parser)
    _add_validate_to_parser(add_image_to_index_parser)
    _add_additional_tag_list_to_parser(add_image_to_index_parser)

    build_image_parser = subparsers.add_parser("build-image")

    _add_oci_repository_to_parser(build_image_parser)
    _add_oci_tag_to_parser(build_image_parser)
    _add_dir_to_parser(build_image_parser, "Path to the build Containerfile")
    _add_oci_platform_to_parser(build_image_parser, False)
    _add_additional_tag_list_to_parser(build_image_parser)
    _add_build_arg_to_parser(build_image_parser)
    _add_oci_archive_to_parser(build_image_parser, False)

    load_image_parser = subparsers.add_parser("load-image")

    _add_oci_archive_to_parser(load_image_parser, False)
    _add_additional_tag_list_to_parser(load_image_parser)

    load_images_from_directory_parser = subparsers.add_parser(
        "load-images-from-directory"
    )

    _add_dir_to_parser(
        load_images_from_directory_parser, "Directory of the build artifacts"
    )

    new_index_parser = subparsers.add_parser("new-index")

    _add_oci_index_args_to_parser(new_index_parser)
    _add_oci_insecure_to_parser(new_index_parser)
    _add_validate_to_parser(new_index_parser)
    _add_additional_tag_list_to_parser(new_index_parser)

    pull_image_parser = subparsers.add_parser("pull-image")

    _add_oci_repository_to_parser(pull_image_parser)
    _add_oci_tag_to_parser(pull_image_parser, False)
    _add_oci_platform_to_parser(pull_image_parser, False)
    _add_oci_insecure_to_parser(pull_image_parser)

    push_image_parser = subparsers.add_parser("push-image")

    _add_oci_repository_to_parser(push_image_parser)
    _add_oci_tag_to_parser(push_image_parser, False)
    _add_oci_destination_to_parser(push_image_parser)
    _add_cname_to_parser(push_image_parser, False)
    _add_arch_to_parser(push_image_parser)
    _add_version_to_parser(push_image_parser)
    _add_commit_to_parser(push_image_parser, False)
    _add_manifest_file_to_parser(push_image_parser)
    _add_cosign_file_to_parser(push_image_parser)
    _add_validate_to_parser(push_image_parser)
    _add_oci_insecure_to_parser(push_image_parser)
    _add_additional_tag_list_to_parser(push_image_parser)

    push_index_from_directory_parser = subparsers.add_parser(
        "push-index-from-directory"
    )

    _add_oci_index_args_to_parser(push_index_from_directory_parser)

    _add_dir_to_parser(
        push_index_from_directory_parser,
        default_value="manifests",
        help_text="Directory to read index entry files from.",
    )

    _add_validate_to_parser(push_index_from_directory_parser)
    _add_oci_insecure_to_parser(push_index_from_directory_parser)
    _add_additional_tag_list_to_parser(push_index_from_directory_parser)

    push_index_tags_parser = subparsers.add_parser("push-index-tags")

    _add_oci_index_args_to_parser(push_index_tags_parser)
    _add_validate_to_parser(push_index_tags_parser)
    _add_oci_insecure_to_parser(push_index_tags_parser)
    _add_oci_tag_to_parser(push_index_tags_parser, multiple=True)

    push_manifest_parser = subparsers.add_parser("push-manifest")

    _add_oci_repository_to_parser(push_manifest_parser)
    _add_cname_to_parser(push_manifest_parser)
    _add_arch_to_parser(push_manifest_parser)
    _add_version_to_parser(push_manifest_parser)
    _add_commit_to_parser(push_manifest_parser)
    _add_dir_to_parser(push_manifest_parser, "Directory of the build artifacts")
    _add_manifest_file_to_parser(push_manifest_parser)
    _add_cosign_file_to_parser(push_manifest_parser)
    _add_validate_to_parser(push_manifest_parser)
    _add_oci_insecure_to_parser(push_manifest_parser)
    _add_additional_tag_list_to_parser(push_manifest_parser)

    push_manifest_tags_parser = subparsers.add_parser("push-manifest-tags")

    _add_oci_repository_to_parser(push_manifest_tags_parser)
    _add_cname_to_parser(push_manifest_tags_parser)
    _add_arch_to_parser(push_manifest_tags_parser)
    _add_version_to_parser(push_manifest_tags_parser)
    _add_commit_to_parser(push_manifest_tags_parser)
    _add_validate_to_parser(push_manifest_tags_parser)
    _add_oci_insecure_to_parser(push_manifest_tags_parser)
    _add_oci_tag_to_parser(push_manifest_tags_parser, multiple=True)

    push_oci_archive_parser = subparsers.add_parser("push-oci-archive")

    _add_oci_repository_to_parser(push_oci_archive_parser)
    _add_oci_tag_to_parser(push_oci_archive_parser)
    _add_oci_archive_to_parser(push_oci_archive_parser)
    _add_oci_image_ref_name_to_parser(push_oci_archive_parser)
    _add_cname_to_parser(push_oci_archive_parser, False)
    _add_arch_to_parser(push_oci_archive_parser)
    _add_version_to_parser(push_oci_archive_parser)
    _add_commit_to_parser(push_oci_archive_parser, False)
    _add_manifest_file_to_parser(push_oci_archive_parser)
    _add_cosign_file_to_parser(push_oci_archive_parser)
    _add_validate_to_parser(push_oci_archive_parser)
    _add_oci_insecure_to_parser(push_oci_archive_parser)
    _add_additional_tag_list_to_parser(push_oci_archive_parser)

    save_image_parser = subparsers.add_parser("save-image")

    _add_oci_repository_to_parser(save_image_parser)
    _add_oci_tag_to_parser(save_image_parser, False)
    _add_oci_archive_to_parser(save_image_parser, False)

    tag_image_parser = subparsers.add_parser("tag-image")

    _add_oci_repository_to_parser(tag_image_parser)
    _add_oci_tag_to_parser(tag_image_parser, False)
    _add_additional_tag_list_to_parser(tag_image_parser)

    return parser


def main() -> None:
    """
    gl-oci provides functionality to handle OCI images. It can pull and push
    images from remote repositories as well as handle GardenLinux artifacts, OCI
    image indices and manifests.

    :since: 0.7.0
    """

    parser = get_parser()
    args = parser.parse_args()

    match args.action:
        case "add-image-to-index":
            manifest_repository = Repository(
                f"{args.repository}:{args.tag}", insecure=args.insecure
            )

            manifest_bytes_data = manifest_repository.read_manifest_bytes()

            image_manifest = ImageManifest.from_bytes(manifest_bytes_data)
            manifest_annotations = image_manifest["annotations"]

            if args.platform:
                platform_data = args.platform.split("/", 2)

                manifest_annotations[ImageManifest.ANNOTATION_OS_ID_KEY] = (
                    platform_data[0]
                )

                if (
                    len(platform_data) > 1
                    and ImageManifest.ANNOTATION_ARCH_KEY not in manifest_annotations
                ):
                    manifest_annotations[ImageManifest.ANNOTATION_ARCH_KEY] = (
                        platform_data[1]
                    )

            index_repository = Repository(
                f"{args.index}:{args.index_tag}", insecure=args.insecure
            )

            image_index = index_repository.read_or_generate_index()
            image_index.add_manifest(image_manifest, manifest_bytes_data)

            index_repository.push_index(image_index, validate=args.validate)

            index_repository.push_index_for_tags(
                image_index, args.additional_tag, args.validate
            )
        case "build-image":
            podman = Podman()

            with PodmanContext() as podman_context:
                if args.oci_archive is None:
                    image_id = podman.build(
                        args.directory,
                        podman=podman_context,
                        platform=args.platform,
                        oci_tag=f"{args.repository}:{args.tag}",
                        build_args=Podman.parse_build_args_list(args.build_arg),
                    )
                else:
                    build_result_data = podman.build_and_save_oci_archive(
                        args.directory,
                        args.oci_archive,
                        podman=podman_context,
                        platform=args.platform,
                        oci_tag=f"{args.repository}:{args.tag}",
                        build_args=Podman.parse_build_args_list(args.build_arg),
                    )

                    _, image_id = build_result_data.popitem()

                if args.additional_tag is not None:
                    podman.tag_list(
                        image_id,
                        Podman.get_image_tag_list(args.repository, args.additional_tag),
                    )

            print(image_id)
        case "load-image":
            podman = Podman()

            with PodmanContext() as podman_context:
                image_id = podman.load_oci_archive(
                    args.oci_archive, podman=podman_context
                )

                if args.additional_tag is not None:
                    podman.tag_list(
                        image_id, args.additional_tag, podman=podman_context
                    )

            print(image_id)
        case "load-images-from-directory":
            result = Podman().load_oci_archives_from_directory(args.directory)
            print(json.dumps(result))
        case "new-index":
            index_repository = Repository(
                f"{args.index}:{args.index_tag}", insecure=args.insecure
            )

            image_index = index_repository.generate_index()
            index_repository.push_index(image_index, validate=args.validate)

            index_repository.push_index_for_tags(
                image_index, args.additional_tag, args.validate
            )
        case "pull-image":
            _set_podman_auth_data_from_env(args.repository)

            image_id = Podman(insecure=args.insecure).pull(
                args.repository, oci_tag=args.tag, platform=args.platform
            )

            print(image_id)
        case "push-image":
            _set_podman_auth_data_from_env(args.repository)

            is_modified = args.cname or args.arch or args.version or args.commit

            is_manifest_read_after_push = (
                is_modified or args.cosign_file or args.validate
            )

            registry_name = args.destination

            if not args.destination:
                if is_manifest_read_after_push and not args.tag:
                    raise RuntimeError(
                        "Tag is required if no push destination is specified"
                    )

                registry_name = f"{args.repository}:{args.tag}"

            Podman(insecure=args.insecure).push(
                args.repository, oci_tag=args.tag, destination=args.destination
            )

            image_manifest: Optional[ImageManifest] = None  # type: ignore[no-redef]
            image_repository = None

            if is_manifest_read_after_push:
                image_repository = Repository(registry_name, insecure=args.insecure)
                manifest_bytes_data = image_repository.read_manifest_bytes()

                image_digest = ImageManifest.get_digest_for_bytes(manifest_bytes_data)
                image_manifest = ImageManifest.from_bytes(manifest_bytes_data)

            if is_modified:
                image_repository.extend_image_manifest(  # type: ignore[union-attr]
                    image_manifest,
                    args.cname,
                    args.arch,
                    args.version,
                    args.commit,
                )

                image_repository.push_manifest(  # type: ignore[union-attr]
                    image_manifest,
                    args.manifest_file,
                    args.additional_tag,
                    args.validate,
                )

                image_digest = image_manifest.digest

            if args.cosign_file:
                print(image_digest, file=open(args.cosign_file, "w"))
        case "push-index-from-directory":
            index_repository = Repository(
                f"{args.index}:{args.index_tag}", insecure=args.insecure
            )

            index_repository.push_index_from_directory(
                args.directory, args.additional_tag, args.validate
            )
        case "push-index-tags":
            index_repository = Repository(
                f"{args.index}:{args.index_tag}", insecure=args.insecure
            )

            image_index = index_repository.read_or_generate_index()
            index_repository.push_index_for_tags(image_index, args.tag, args.validate)
        case "push-manifest":
            tag = ImageManifest.get_tag_for_image_manifest_values(
                args.cname, args.arch, args.version, args.commit
            )

            repository = Repository(f"{args.repository}:{tag}", insecure=args.insecure)

            manifest = repository.read_or_generate_manifest(
                args.cname, args.arch, args.version, args.commit
            )

            if not isinstance(manifest, ImageManifest):
                raise RuntimeError("Data given for OCI image manifest is incomplete")

            repository.push_manifest_and_artifacts_from_directory(
                manifest,
                args.directory,
                args.manifest_file,
                args.additional_tag,
                args.validate,
            )

            if args.cosign_file:
                print(manifest.digest, file=open(args.cosign_file, "w"))
        case "push-manifest-tags":
            tag = ImageManifest.get_tag_for_image_manifest_values(
                args.cname, args.arch, args.version, args.commit
            )

            repository = Repository(f"{args.repository}:{tag}", insecure=args.insecure)

            manifest = repository.read_or_generate_manifest(
                args.cname, args.arch, args.version, args.commit
            )

            repository.push_manifest_for_tags(manifest, args.tag, args.validate)
        case "push-oci-archive":
            additional_tags = args.additional_tag

            if args.cname and args.arch and args.version and args.commit:
                tag = ImageManifest.get_tag_for_image_manifest_values(
                    args.cname, args.arch, args.version, args.commit
                )

                if tag != args.tag:
                    additional_tags.append(args.tag)
            else:
                tag = args.tag

            repository = Repository(f"{args.repository}:{tag}", insecure=args.insecure)

            repository.push_oci_archive(args.oci_archive, args.oci_image_ref_name)

            image_manifest: Optional[ImageManifest] = None  # type: ignore[no-redef]
            is_modified = args.cname or args.arch or args.version or args.commit

            if is_modified or args.cosign_file:
                manifest_bytes_data = repository.read_manifest_bytes()

                image_digest = ImageManifest.get_digest_for_bytes(manifest_bytes_data)
                image_manifest = ImageManifest.from_bytes(manifest_bytes_data)

            if is_modified:
                repository.extend_image_manifest(
                    image_manifest,
                    args.cname,
                    args.arch,
                    args.version,
                    args.commit,
                )

                repository.push_manifest(
                    image_manifest,
                    args.manifest_file,
                    additional_tags,
                )

                image_digest = image_manifest.digest

            if args.cosign_file:
                print(image_digest, file=open(args.cosign_file, "w"))
        case "save-image":
            podman = Podman()

            image_id = podman.get_image_id(args.repository, oci_tag=args.tag)
            podman.save_oci_archive(image_id, args.oci_archive, oci_tag=args.tag)
        case "tag-image":
            podman = Podman()

            with PodmanContext() as podman_context:
                image_id = podman.get_image_id(
                    args.repository, podman=podman_context, oci_tag=args.tag
                )

                if args.additional_tag is not None:
                    podman.tag_list(
                        image_id,
                        Podman.get_image_tag_list(args.repository, args.additional_tag),
                        podman=podman_context,
                    )


def _set_podman_auth_data_from_env(registry_url: str) -> None:
    """
    Sets the default registry auth data for Podman.

    :param registry_url: Registry URL

    :since: 1.0.3
    """

    if "/" not in registry_url:
        return None

    registry_host = registry_url.split("/", 1)[0]

    password = getenv("GL_CLI_REGISTRY_PASSWORD", "")
    token = getenv("GL_CLI_REGISTRY_TOKEN", "")
    username = getenv("GL_CLI_REGISTRY_USERNAME", "gardenlinux")

    auth_data = {
        registry_host: {
            "token": token,
            "username": username,
            "password": password,
        }
    }

    if password:
        PodmanContext.set_default_registry_auth_data(auth_data)


if __name__ == "__main__":
    main()
